import json

with open('data/plan_v7.json', encoding='utf-8') as f:
    plan = json.load(f)

phase1 = plan['phases'][0]
print('Phase:', phase1['name'])
print('Checklist:')
for item in phase1.get('checklist', []):
    print(f"  - {item.get('id','?')}: {item.get('task','')} [{item.get('status','')}]")

print()
print('Week 1 tasks:')
for w in plan.get('weeks', []):
    if w.get('week') == 1:
        for t in w.get('tasks', []):
            print(f"  - {t.get('task','')}")
        break
