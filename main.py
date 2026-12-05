import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

from life import make_grid, populate_grid_random, step

app = FastAPI()
WEB_DIR = Path(__file__).resolve().parent / "web"


@app.get("/")
def index():
    return HTMLResponse((WEB_DIR / "index.html").read_text(encoding="utf-8"))


@app.websocket("/ws")
async def ws(ws: WebSocket):
    await ws.accept()

    width, height = 40, 24
    grid = make_grid(width, height)
    for x, y in ((6, 5), (7, 6), (5, 7), (6, 7), (7, 7)):
        grid[y][x] = 1
    grid[15][15:23] = [1] * 8
    grid[15][24:29] = [1] * 5

    mode, generation, fps = "edit", 0, 5
    brush = None
    loop = asyncio.get_running_loop()
    next_step = loop.time()

    try:
        while True:
            await ws.send_json({"grid": grid, "mode": mode, "generation": generation})
            timeout = max(0.001, next_step - loop.time()) if mode == "run" else None
            try:
                message = await asyncio.wait_for(ws.receive(), timeout)
            except asyncio.TimeoutError:
                grid = step(grid)
                generation += 1
                next_step = loop.time() + 1 / fps
                continue
            if message["type"] == "websocket.disconnect":
                break

            try:
                command = json.loads(message.get("text") or "null")
            except json.JSONDecodeError:
                continue

            if not isinstance(command, dict):
                continue
            action = command.get("action")
            if action == "resume":
                mode = "run"
                next_step = loop.time() + 1 / fps
            elif action == "pause":
                mode = "pause"
            elif action == "edit":
                mode = "edit"
            elif action == "step":
                mode = "pause"
                grid = step(grid)
                generation += 1
            elif action == "clear":
                grid = make_grid(width, height)
                mode, generation = "edit", 0
                brush = None
            elif action in ("toggle_cell", "start_stroke") and mode == "edit":
                x, y = command.get("x"), command.get("y")
                if type(x) is int and type(y) is int and 0 <= x < width and 0 <= y < height:
                    grid[y][x] = 1 - grid[y][x]
                    if action == "start_stroke":
                        brush = grid[y][x]
            elif action == "paint_cells" and mode == "edit" and brush is not None:
                cells = command.get("cells")
                if isinstance(cells, list) and len(cells) <= max(width, height):
                    for cell in cells:
                        if not isinstance(cell, list) or len(cell) != 2:
                            continue
                        x, y = cell
                        if type(x) is int and type(y) is int and 0 <= x < width and 0 <= y < height:
                            grid[y][x] = brush
            elif action == "set_speed":
                speed = command.get("fps")
                if type(speed) is int and 1 <= speed <= 20:
                    fps = speed
                    next_step = loop.time() + 1 / fps
            elif action == "randomize":
                density = command.get("density")
                if type(density) in (float, int) and 0 <= density <= 1:
                    grid = make_grid(width, height)
                    populate_grid_random(grid, density)
                    mode, generation = "pause", 0
            elif action == "resize":
                w, h = command.get("width"), command.get("height")
                if type(w) is int and type(h) is int and 3 <= w <= 120 and 3 <= h <= 80:
                    width, height = w, h
                    grid = make_grid(width, height)
                    mode, generation = "edit", 0
                    brush = None
            if mode != "edit":
                brush = None
    except WebSocketDisconnect:
        pass
