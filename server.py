import asyncio
import websockets
import json
import time
import uuid
import math
import hashlib
from collections import defaultdict

PORT = 8765
users = {}
groups = {}
sessions = {}
messages = defaultdict(list)

def make_user(email, pw, nick):
    uid = hashlib.sha256(email.encode()).hexdigest()[:16]
    if uid in users:
        if users[uid].get("pw") == hashlib.sha256(pw.encode()).hexdigest():
            users[uid]["status"] = "online"
            return users[uid]
        return None
    users[uid] = {
        "id": uid,
        "email": email,
        "pw": hashlib.sha256(pw.encode()).hexdigest(),
        "nick": nick or email.split("@")[0],
        "status": "online",
        "x": 0,
        "y": 0,
        "group": None
    }
    return users[uid]

async def handle(ws, path):
    uid = None
    try:
        async for raw in ws:
            data = json.loads(raw)
            act = data.get("action")
            
            if act == "login":
                u = make_user(data.get("email", ""), data.get("pw", ""), data.get("nick", ""))
                if u:
                    uid = u["id"]
                    sessions[ws] = uid
                    await ws.send(json.dumps({"type": "login_ok", "user": {"id": uid, "nick": u["nick"]}}))
                else:
                    await ws.send(json.dumps({"type": "login_fail"}))
            
            elif act == "guest":
                uid = f"guest_{uuid.uuid4().hex[:8]}"
                users[uid] = {
                    "id": uid,
                    "nick": f"Guest_{uid[6:10]}",
                    "status": "online",
                    "x": 0,
                    "y": 0,
                    "group": None
                }
                sessions[ws] = uid
                await ws.send(json.dumps({"type": "login_ok", "user": {"id": uid, "nick": users[uid]["nick"]}}))
            
            elif act == "pos" and uid:
                users[uid]["x"] = data.get("x", 0)
                users[uid]["y"] = data.get("y", 0)
                await ws.send(json.dumps({"type": "radar", "players": get_nearby(uid)}))
            
            elif act == "create_group" and uid:
                gid = f"GRP-{uuid.uuid4().hex[:8].upper()}"
                groups[gid] = {
                    "id": gid,
                    "name": data.get("name", "Group"),
                    "owner": uid,
                    "members": [uid]
                }
                users[uid]["group"] = gid
                await ws.send(json.dumps({"type": "group_created", "group": groups[gid]}))
            
            elif act == "join_group" and uid:
                gid = data.get("gid")
                if gid in groups and uid not in groups[gid]["members"]:
                    old = users[uid].get("group")
                    if old and old in groups and uid in groups[old]["members"]:
                        groups[old]["members"].remove(uid)
                    groups[gid]["members"].append(uid)
                    users[uid]["group"] = gid
                    await ws.send(json.dumps({"type": "group_joined", "gid": gid}))
            
            elif act == "chat" and uid:
                gid = users[uid].get("group")
                if gid and gid in groups:
                    msg = {
                        "id": f"m_{uuid.uuid4().hex[:6]}",
                        "user": users[uid]["nick"],
                        "text": data.get("text", ""),
                        "time": time.time()
                    }
                    messages[gid].append(msg)
                    for w, sid in sessions.items():
                        if sid in groups[gid]["members"]:
                            try:
                                await w.send(json.dumps({"type": "chat", "msg": msg}))
                            except:
                                pass
    
    except:
        pass
    finally:
        if uid and uid in users:
            users[uid]["status"] = "offline"
        if ws in sessions:
            del sessions[ws]

def get_nearby(uid, mx=600):
    if uid not in users:
        return []
    u = users[uid]
    gid = u.get("group")
    if not gid or gid not in groups:
        return []
    res = []
    for mid in groups[gid]["members"]:
        if mid == uid or mid not in users:
            continue
        m = users[mid]
        if m["status"] != "online":
            continue
        d = math.hypot(u["x"] - m["x"], u["y"] - m["y"])
        if d <= mx:
            res.append({"id": mid, "nick": m["nick"], "dist": d})
    return sorted(res, key=lambda x: x["dist"])

async def main():
    print(f"Server running on port {PORT}")
    async with websockets.serve(handle, "0.0.0.0", PORT):
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
