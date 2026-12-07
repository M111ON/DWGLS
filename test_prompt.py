import json, urllib.request
special = open('chat_template.txt',encoding='utf-8').read().splitlines()[74]
# extract the special marker between quotes
start = special.find(chr(34)) + 1
end = special.find(chr(34), start)
marker = special[start:end]
bos = '<|startoftext|>'
prompt = bos + marker + 'user\nHello\n' + marker + 'assistant\n'
data = json.dumps({'prompt': prompt, 'n_predict': 20}).encode()
req = urllib.request.Request('http://127.0.0.1:8101/v1/completions', data=data, headers={'Content-Type':'application/json'})
with urllib.request.urlopen(req, timeout=60) as resp:
    r = json.loads(resp.read())
    print('RESPONSE:', r['choices'][0]['text'])
