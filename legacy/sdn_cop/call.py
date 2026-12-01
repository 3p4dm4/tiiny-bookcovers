import sys, json, time, urllib.request
model, out = sys.argv[1], sys.argv[2]
brief = open(sys.argv[3]).read()
body = {"model": model, "messages": [{"role": "user", "content": brief}],
        "max_tokens": 16000, "temperature": 0.8}
if not model.startswith("cloud/"):
    body.update({"reasoning_effort": "high", "chat_template_kwargs": {"enable_thinking": True},
                 "thinking_token_budget": 8192})
req = urllib.request.Request("http://127.0.0.1:4000/v1/chat/completions", json.dumps(body).encode(),
                             {"Content-Type": "application/json", "X-Caller-Id": "sole-di-notte-copertina"})
t = time.time()
try:
    r = json.load(urllib.request.urlopen(req, timeout=1500))
    m = r["choices"][0]["message"]
    txt = m.get("content") or m.get("reasoning_content") or ""
    open(out, "w").write(txt)
    print(model, "OK", round(time.time()-t), "s", len(txt), "chars", r.get("usage"))
except Exception as e:
    print(model, "ERR", round(time.time()-t), "s", repr(e)[:500])
    if hasattr(e, "read"): print(e.read()[:500])
