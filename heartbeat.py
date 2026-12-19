from check import now,read,save,END,HERE
from datetime import datetime,timedelta
import subprocess,os,json
if now()>=END:raise SystemExit(0)
repo='repos/'+os.environ['GITHUB_REPOSITORY']
flow=repo+'/actions/workflows/check.yml'
state=subprocess.check_output(['gh','api',flow,'--jq','.state'],text=True).strip()
repair=''
if state=='disabled_inactivity':
 subprocess.run(['gh','api','-X','PUT',flow+'/enable'],check=True)
 subprocess.run(['gh','api','-X','POST',flow+'/dispatches','-f','ref=main'],check=True)
 repair='已恢复因无活动停用的主巡检并请求即时检查。'
file=HERE/'history/latest.json';latest=read(file) if file.exists() else {}
last=latest.get('finish')
commit=json.loads(subprocess.check_output(['gh','api',repo+'/commits?sha=main&path=history/latest.json&per_page=1'],text=True))
archived=commit[0]['commit']['committer']['date'] if commit else None
problem=state!='active' or not last or now()-datetime.fromisoformat(last)>timedelta(hours=14) or not archived or now()-datetime.fromisoformat(archived)>timedelta(hours=14)
p=HERE/'history/watchdog.json';prev=read(p).get('abnormal') if p.exists() else False
msg=f'北京时间 {now().isoformat(timespec="minutes")}。主巡检状态 {state}，最近完整检查 {last}，默认分支最近真实观测提交 {archived}。上次站点状态 {latest.get("state")}。'+repair
if problem:msg+=' 请查看 Actions 中 Campus availability 并恢复该工作流；站点当前健康状况需重新验证。'
print(msg)
with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:f.write(msg+'\n')
if problem!=prev:
 save(p,dict(abnormal=problem,message=msg))
 for cmd in [['git','config','user.name','Campus status recorder'],['git','config','user.email','41898282+github-actions[bot]@users.noreply.github.com'],['git','add','history/watchdog.json'],['git','commit','-m','Record monitor heartbeat transition'],['git','pull','--rebase','origin','main'],['git','push','origin','HEAD:main']]:subprocess.run(cmd,check=True)
 if problem:raise SystemExit(1)
