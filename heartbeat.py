from check import now,read,save,END,HERE
from datetime import datetime,timedelta
import subprocess,os
if now()>=END:raise SystemExit(0)
state=subprocess.check_output(['gh','api','repos/'+os.environ['GITHUB_REPOSITORY']+'/actions/workflows/check.yml','--jq','.state'],text=True).strip()
file=HERE/'history/latest.json';latest=read(file) if file.exists() else {}
last=latest.get('finish');problem=state!='active' or not last or now()-datetime.fromisoformat(last)>timedelta(hours=14)
p=HERE/'history/watchdog.json';prev=read(p).get('abnormal') if p.exists() else False
msg=f'北京时间 {now().isoformat(timespec="minutes")}。主巡检状态 {state}，最近完整检查 {last}。上次双站状态 {latest.get("state")}。'
if problem:msg+=' 请查看 Actions 中 Campus availability 并恢复该工作流；站点当前健康状况需重新验证。'
print(msg)
with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:f.write(msg+'\n')
if problem!=prev:
 save(p,dict(abnormal=problem,message=msg))
 for cmd in [['git','config','user.name','Campus status recorder'],['git','config','user.email','41898282+github-actions[bot]@users.noreply.github.com'],['git','add','history/watchdog.json'],['git','commit','-m','Record monitor heartbeat transition'],['git','pull','--rebase','origin','main'],['git','push','origin','HEAD:main']]:subprocess.run(cmd,check=True)
 if problem:raise SystemExit(1)
