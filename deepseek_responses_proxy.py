#!/usr/bin/env python3
import json
import os
import ssl
import time
import uuid
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
HOST = "127.0.0.1"
PORT = int(os.environ.get("DEEPSEEK_RESPONSES_PROXY_PORT", "8789"))
SSL_CONTEXT = ssl._create_unverified_context()


def _text_from_content(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for item in content:
        if isinstance(item, dict):
            text = item.get("text")
            if text:
                parts.append(text)
    return "\n".join(parts)


def responses_input_to_chat_messages(req):
    messages = []
    instructions = req.get("instructions")
    if instructions:
        messages.append({"role": "system", "content": instructions})

    for item in req.get("input") or []:
        item_type = item.get("type")
        if item_type == "message":
            role = item.get("role", "user")
            if role == "developer":
                role = "system"
            messages.append({
                "role": role,
                "content": _text_from_content(item.get("content")),
            })
        elif item_type == "function_call":
            call_id = item.get("call_id") or item.get("id") or f"call_{uuid.uuid4().hex}"
            messages.append({
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": call_id,
                    "type": "function",
                    "function": {
                        "name": item.get("name", ""),
                        "arguments": item.get("arguments", "") or "{}",
                    },
                }],
            })
        elif item_type == "function_call_output":
            messages.append({
                "role": "tool",
                "tool_call_id": item.get("call_id", ""),
                "content": item.get("output", ""),
            })

    return messages


def responses_tools_to_chat_tools(tools):
    chat_tools = []
    for tool in tools or []:
        if tool.get("type") != "function":
            continue
        chat_tools.append({
            "type": "function",
            "function": {
                "name": tool.get("name", ""),
                "description": tool.get("description", ""),
                "parameters": tool.get("parameters") or {"type": "object", "properties": {}},
            },
        })
    return chat_tools


def sse(handler, event):
    handler.wfile.write(("data: " + json.dumps(event, ensure_ascii=False) + "\n\n").encode("utf-8"))
    handler.wfile.flush()


def make_completed_response(response_id, model, output):
    return {
        "id": response_id,
        "object": "response",
        "created_at": int(time.time()),
        "model": model,
        "status": "completed",
        "output": output,
    }


class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if self.path == "/health":
            body = b"ok\n"
            self.send_response(200)
            self.send_header("content-type", "text/plain")
            self.send_header("content-length", str(len(body)))
            self.send_header("connection", "close")
            self.end_headers()
            self.wfile.write(body)
            self.close_connection = True
            return
        self.send_error(404)

    def do_POST(self):
        if not self.path.rstrip("/").endswith("/responses"):
            self.send_error(404)
            return

        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            self._json_error(500, "DEEPSEEK_API_KEY is not set")
            return

        try:
            length = int(self.headers.get("content-length", "0"))
            req = json.loads(self.rfile.read(length) or b"{}")
        except Exception as exc:
            self._json_error(400, f"invalid request JSON: {exc}")
            return

        model = req.get("model") or "deepseek-v4-pro"
        chat_body = {
            "model": model,
            "messages": responses_input_to_chat_messages(req),
            "stream": True,
            "reasoning_effort": "high",
            "thinking": {"type": "enabled"},
        }

        tools = responses_tools_to_chat_tools(req.get("tools"))
        if tools:
            chat_body["tools"] = tools
            chat_body["tool_choice"] = req.get("tool_choice", "auto")

        for key in ("temperature", "top_p", "max_tokens", "presence_penalty", "frequency_penalty"):
            if key in req:
                chat_body[key] = req[key]

        upstream_req = urllib.request.Request(
            DEEPSEEK_URL,
            data=json.dumps(chat_body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            method="POST",
        )

        response_id = "resp_" + uuid.uuid4().hex
        output = []
        text_item_id = None
        text_buffer = []
        tool_items = {}

        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("cache-control", "no-cache")
        self.send_header("connection", "close")
        self.end_headers()
        sse(self, {
            "type": "response.created",
            "response": {
                "id": response_id,
                "object": "response",
                "created_at": int(time.time()),
                "model": model,
                "status": "in_progress",
                "output": [],
            },
        })

        try:
            with urllib.request.urlopen(upstream_req, timeout=300, context=SSL_CONTEXT) as upstream:
                for raw in upstream:
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    choice = (chunk.get("choices") or [{}])[0]
                    delta = choice.get("delta") or {}

                    content = delta.get("content")
                    if content:
                        if text_item_id is None:
                            text_item_id = "msg_" + uuid.uuid4().hex
                            sse(self, {
                                "type": "response.output_item.added",
                                "output_index": len(output),
                                "item": {
                                    "id": text_item_id,
                                    "type": "message",
                                    "role": "assistant",
                                    "status": "in_progress",
                                    "content": [],
                                },
                            })
                            sse(self, {
                                "type": "response.content_part.added",
                                "item_id": text_item_id,
                                "output_index": len(output),
                                "content_index": 0,
                                "part": {"type": "output_text", "text": ""},
                            })
                        text_buffer.append(content)
                        sse(self, {
                            "type": "response.output_text.delta",
                            "item_id": text_item_id,
                            "output_index": len(output),
                            "content_index": 0,
                            "delta": content,
                        })

                    for tool_delta in delta.get("tool_calls") or []:
                        idx = str(tool_delta.get("index", 0))
                        tool = tool_items.get(idx)
                        if tool is None:
                            item_id = "fc_" + uuid.uuid4().hex
                            call_id = tool_delta.get("id") or "call_" + uuid.uuid4().hex
                            tool = {
                                "id": item_id,
                                "type": "function_call",
                                "status": "in_progress",
                                "name": "",
                                "call_id": call_id,
                                "arguments": "",
                                "output_index": len(output) + len(tool_items),
                            }
                            tool_items[idx] = tool
                            sse(self, {
                                "type": "response.output_item.added",
                                "output_index": tool["output_index"],
                                "item": {k: v for k, v in tool.items() if k != "output_index"},
                            })
                        fn = tool_delta.get("function") or {}
                        if fn.get("name"):
                            tool["name"] = fn["name"]
                        if fn.get("arguments"):
                            tool["arguments"] += fn["arguments"]
                            sse(self, {
                                "type": "response.function_call_arguments.delta",
                                "item_id": tool["id"],
                                "output_index": tool["output_index"],
                                "delta": fn["arguments"],
                            })
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            sse(self, {
                "type": "response.failed",
                "response": {
                    "id": response_id,
                    "object": "response",
                    "created_at": int(time.time()),
                    "model": model,
                    "status": "failed",
                    "error": {"message": detail or str(exc)},
                },
            })
            return
        except Exception as exc:
            sse(self, {
                "type": "response.failed",
                "response": {
                    "id": response_id,
                    "object": "response",
                    "created_at": int(time.time()),
                    "model": model,
                    "status": "failed",
                    "error": {"message": str(exc)},
                },
            })
            return

        if text_item_id is not None:
            text = "".join(text_buffer)
            text_item = {
                "id": text_item_id,
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": text}],
            }
            sse(self, {
                "type": "response.output_text.done",
                "item_id": text_item_id,
                "output_index": len(output),
                "content_index": 0,
                "text": text,
            })
            sse(self, {
                "type": "response.content_part.done",
                "item_id": text_item_id,
                "output_index": len(output),
                "content_index": 0,
                "part": {"type": "output_text", "text": text},
            })
            sse(self, {"type": "response.output_item.done", "output_index": len(output), "item": text_item})
            output.append(text_item)

        for _, tool in sorted(tool_items.items(), key=lambda item: item[1]["output_index"]):
            tool["status"] = "completed"
            clean_tool = {k: v for k, v in tool.items() if k != "output_index"}
            sse(self, {
                "type": "response.function_call_arguments.done",
                "item_id": tool["id"],
                "output_index": tool["output_index"],
                "arguments": tool["arguments"],
            })
            sse(self, {"type": "response.output_item.done", "output_index": tool["output_index"], "item": clean_tool})
            output.append(clean_tool)

        sse(self, {
            "type": "response.completed",
            "response": make_completed_response(response_id, model, output),
        })
        self.close_connection = True

    def _json_error(self, status, message):
        body = json.dumps({"error": {"message": message}}, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.send_header("connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)


def main():
    server = ThreadingHTTPServer((HOST, PORT), ProxyHandler)
    print(f"DeepSeek Responses proxy listening on http://{HOST}:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
