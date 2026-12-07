lines = open('chat_template.txt', encoding='utf-8').read().splitlines()
line = lines[74]
start = line.find('"') + 1
end = line.find('"', start)
special = line[start:end]
print('special repr:', repr(special))
print('len:', len(special))
for ch in special:
    print('ord:', hex(ord(ch)))
print('bytes:', special.encode('utf-8'))