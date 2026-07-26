import json

path = 'data/plan_v7.json'
with open(path, encoding='utf-8') as f:
    plan = json.load(f)

cl = plan['phases'][1]['checklist']

# Mark confirmed completed items
cl[0]['done'] = True   # CMake 工程化的多进程 echo 服务器 (done 7/21)
cl[1]['done'] = True   # bug-lab 五个故障实验 (zombie_process 刚完成)
cl[5]['done'] = True   # CMakeLists.txt Debug/Release 构建配置 (done 7/19-20)

done = sum(1 for c in cl if c['done'])
plan['phases'][1]['progress'] = int(done / len(cl) * 100)

with open(path, 'w', encoding='utf-8') as f:
    json.dump(plan, f, ensure_ascii=False, indent=2)

print(f"已更新：{done}/{len(cl)} 项完成 ({plan['phases'][1]['progress']}%)")
print("已完成项：")
for i, c in enumerate(cl):
    status = "✅" if c['done'] else "⬜"
    print(f"  {status} {c['text']}")
