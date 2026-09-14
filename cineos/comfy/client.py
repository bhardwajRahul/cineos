from __future__ import annotations

import json
import random
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import websocket

from cineos.config import settings


class ComfyUIClient:
    def __init__(self):
        self.base = f"http://{settings.comfy_host}"

    def health(self) -> dict:
        with urllib.request.urlopen(f"{self.base}/system_stats", timeout=10) as r:
            return json.loads(r.read().decode())

    def queue(self, workflow: dict, client_id: str) -> str:
        payload = json.dumps({"prompt": workflow, "client_id": client_id}).encode("utf-8")
        req = urllib.request.Request(f"{self.base}/prompt", data=payload, headers={"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode())
        except Exception as exc:
            raise RuntimeError(f"ComfyUI /prompt failed: {exc}") from exc
        if "prompt_id" not in data:
            raise RuntimeError(f"ComfyUI rejected workflow: {data}")
        return data["prompt_id"]

    def wait(self, prompt_id: str, client_id: str, timeout: float = 1800) -> None:
        ws = websocket.WebSocket()
        ws.settimeout(15)
        ws.connect(f"ws://{settings.comfy_host}/ws?clientId={urllib.parse.quote(client_id)}")
        started = time.time()
        try:
            while time.time() - started < timeout:
                try:
                    raw = ws.recv()
                except websocket.WebSocketTimeoutException:
                    continue
                if isinstance(raw, bytes):
                    continue
                msg = json.loads(raw)
                typ = msg.get("type")
                data = msg.get("data", {})
                if typ == "execution_error" and data.get("prompt_id") == prompt_id:
                    raise RuntimeError(f"ComfyUI execution error: {msg}")
                if typ == "executing" and data.get("prompt_id") == prompt_id and data.get("node") is None:
                    return
            raise TimeoutError(f"ComfyUI job timed out after {timeout}s: {prompt_id}")
        finally:
            try:
                ws.close()
            except Exception:
                pass

    def history(self, prompt_id: str) -> dict:
        with urllib.request.urlopen(f"{self.base}/history/{urllib.parse.quote(prompt_id)}", timeout=30) as r:
            return json.loads(r.read().decode())

    def download_video(self, prompt_id: str, output_path: Path) -> Path:
        history = self.history(prompt_id)
        if prompt_id not in history:
            raise RuntimeError(f"ComfyUI history missing prompt {prompt_id}")
        outputs = history[prompt_id].get("outputs", {})
        node = outputs.get(settings.comfy_save_node, {})
        videos = node.get("videos") or node.get("images") or []
        if not videos:
            raise RuntimeError(f"No video artifact in SaveVideo node {settings.comfy_save_node}: {outputs.keys()}")
        meta = videos[0]
        query = urllib.parse.urlencode({
            "filename": meta["filename"],
            "subfolder": meta.get("subfolder", ""),
            "type": meta.get("type", settings.comfy_output_type),
        })
        output_path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(f"{self.base}/view?{query}", str(output_path))
        if not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError(f"Downloaded ComfyUI output is empty: {output_path}")
        return output_path

    def render(self, prompt: str, duration: float, output_path: Path, seed: int | None = None) -> Path:
        with settings.comfy_workflow.open("r", encoding="utf-8") as f:
            workflow = json.load(f)
        workflow = json.loads(json.dumps(workflow))
        workflow[settings.comfy_prompt_node]["inputs"]["prompt"] = prompt
        workflow[settings.comfy_seed_node]["inputs"]["noise_seed"] = seed or random.randint(1, 10**15)
        workflow[settings.comfy_duration_node]["inputs"]["value"] = float(duration)
        client_id = str(uuid.uuid4())
        prompt_id = self.queue(workflow, client_id)
        self.wait(prompt_id, client_id)
        return self.download_video(prompt_id, output_path)
