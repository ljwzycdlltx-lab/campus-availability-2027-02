"""Read-only tests of the specified public game origins. Requires Python 3.11+."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from urllib.parse import urlsplit,urljoin
from urllib.request import Request,build_opener,HTTPRedirectHandler
import os,sys,json,ssl,socket,time,hashlib,subprocess
from certificates import inspect,rotation
HERE=Path(__file__).resolve().parent
CST=timezone(timedelta(hours=8))
END=datetime(2027,3,1,tzinfo=CST)
def now():return datetime.now(CST)
def read(p):return json.loads(p.read_text('utf-8'))
def save(p,data):
 p.parent.mkdir(exist_ok=True,parents=True)
 p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n','utf-8')
class NoRedirect(HTTPRedirectHandler):
 def redirect_request(self,*args):return None
def validate(body,entry,name):
 if name=='index.html':
  if not all(marker in body for marker in [b'data-mobile-release="r1"',b'mobile-r1',b'campusFiles',b'optScores',b'<style>']):raise ValueError('首页内容错误，可能为登录/停用页或错误版本')
 if hashlib.sha256(body).hexdigest()!=entry:raise ValueError(name+' 内容与正式发布版本不一致')
def getfile(url,name,digest):
 t=time.monotonic()
 req=Request(url if name=='index.html' else urljoin(url,name),headers={'User-Agent':'CampusCourseAvailability/1.2','Accept-Encoding':'identity'})
 with build_opener(NoRedirect()).open(req,timeout=22) as r:
  if r.status!=200:raise ValueError(f'{name}: HTTP {r.status}')
  body=r.read(4_000_001)
  validate(body,digest,name)
  return dict(file=name,status=r.status,bytes=len(body),ms=round((time.monotonic()-t)*1000))
def attempt(url,label,browser):
 host=urlsplit(url).hostname;start=time.monotonic()
 ips,edges=inspect(host)
 expires=min(datetime.fromisoformat(e['expires']) for e in edges)
 remaining=expires-now()
 warning=5 if remaining<=timedelta(days=5) else 14 if remaining<=timedelta(days=14) else 0
 baseline=read(HERE/'certificate-baseline.json').get(label)
 tls_state=rotation(edges,baseline,END) if baseline else '已校验主机名、有效期和信任链'
 manifest=read(HERE/'manifest.json')
 with ThreadPoolExecutor(max_workers=5) as pool:files=list(pool.map(lambda n:getfile(url,n,manifest[n]),manifest))
 result=dict(addresses=ips,tls=edges[0]['tls'],certificateExpires=expires.isoformat(),certificateEdges=edges,
             certificateStatus=tls_state,certificateWarningDays=warning,resources=files,elapsedMs=round((time.monotonic()-start)*1000))
 if browser:
  cmd=['node',str(HERE/'browser.cjs'),url,label]
  run=subprocess.run(cmd,capture_output=True,text=True,encoding='utf8',timeout=120)
  if run.returncode:raise RuntimeError('浏览器未通过：'+run.stderr[-650:])
  result['browser']=json.loads(run.stdout)
 return result
def retry(fn,pause=time.sleep):
 errors=[]
 for i,delay in enumerate([0,30,60],1):
  if delay:pause(delay)
  try:return dict(ok=True,attempts=i,previousErrors=errors,observed=fn())
  except Exception as e:errors.append(str(e)[:700])
 return dict(ok=False,attempts=3,errors=errors)
def transition(previous,status):
 return '持续' if previous==status else '恢复' if previous is False and status else '新异常' if not status else '正常'
def check():
 if now()>=END:raise SystemExit('巡检期限已结束')
 cfg=read(HERE/'sites.json');t=now();start=t.isoformat(timespec='seconds')
 history=HERE/'history';old=read(history/'latest.json') if (history/'latest.json').exists() else {}
 with ThreadPoolExecutor(max_workers=2) as pool:
  futures={k:pool.submit(retry,lambda k=k,url=url:attempt(url,k,True)) for k,url in cfg.items()}
  status={k:f.result() for k,f in futures.items()}
 changes={k:transition(old.get('state',{}).get(k),v['ok']) for k,v in status.items()}
 warnings=dict(old.get('certificateWarnings',{}))
 certificate_alerts=[]
 for k,v in status.items():
  if not v['ok']:continue
  observation=v['observed'];band=observation['certificateWarningDays']
  if band and warnings.get(k)!=band:certificate_alerts.append(k)
  warnings[k]=band
  save(history/(k+'-certificate.json'),dict(checked=now().isoformat(timespec='seconds'),status=observation['certificateStatus'],
       minimumExpiry=observation['certificateExpires'],warningDays=band,edges=observation['certificateEdges']))
 row=dict(start=start,finish=now().isoformat(timespec='seconds'),state={k:v['ok'] for k,v in status.items()},changes=changes,certificateWarnings=warnings,sites=status)
 key=t.strftime('%Y-%m-%d/%H%M%S')+'-'+os.getenv('GITHUB_RUN_ID','local')
 save(history/(key+'.json'),row);save(history/'latest.json',{k:v for k,v in row.items() if k!='sites'})
 ok=[k for k,v in status.items() if v['ok']]
 guide=('使用主站二维码' if 'main' in ok else '使用备用站二维码' if 'backup' in ok else '使用已交付的电脑离线入口')
 lines=[f'北京时间 {start}。{guide}。']
 for k,v in status.items():
  name={'main':'主站','backup':'备用站'}[k]
  lines.append(f"{name}：{changes[k]}；{'通过' if v['ok'] else '异常'}；尝试 {v['attempts']} 次。"+('' if v['ok'] else '最近错误：'+v['errors'][-1]))
  if v['ok']:
   o=v['observed'];lines.append(name+'证书：'+o['certificateStatus']+'；最早到期 '+o['certificateExpires']+'。')
   if warnings[k]:lines.append(f"距到期不超过 {warnings[k]} 天。请查看证书跟踪记录，预先准备另一入口和离线包。")
 if any(not v['ok'] for v in status.values()):lines.append('请检查失败站的证书、托管状态和资源清单；必要时用恢复包恢复至该平台的独立项目。')
 text='\n\n'.join(lines);print(text)
 if os.getenv('GITHUB_STEP_SUMMARY'):
  with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:f.write(text+'\n')
  with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:f.write('notify='+str('新异常' in changes.values() or bool(certificate_alerts)).lower()+'\n')
def selftest():
 def problem():raise ValueError('模拟 HTTP 503')
 sleeps=[];r=retry(problem,sleeps.append);assert r['attempts']==3 and sleeps==[30,60] and not r['ok']
 seq=iter([False,True])
 r=retry(lambda:True if next(seq) else problem(),lambda s:None);assert r['ok'] and r['attempts']==2
 for body,name in [(b'<html>Login</html>','index.html'),(b'wrong', 'mobile-r1/runner.js')]:
  try:validate(body,'0'*64,name)
  except ValueError:pass
  else:raise AssertionError('未检出异常')
 assert [transition(None,False),transition(False,False),transition(False,True)]==['新异常','持续','恢复']
 assert datetime(2027,2,28,23,59,tzinfo=CST)<END<=datetime(2027,3,1,tzinfo=CST)
 baseline={'expires':'2027-02-26T23:45:44+00:00','fingerprints':['old']}
 old={'expires':baseline['expires'],'fingerprint':'old'}
 new={'expires':'2027-04-01T00:00:00+00:00','fingerprint':'new'}
 assert rotation([old],baseline,END).startswith('仍出示')
 assert rotation([old,new],baseline,END).startswith('已观测换证')
 assert rotation([new],baseline,END).startswith('已实测换证')
 print('模拟验证通过：503连续三次、30/60秒重试策略、短时故障恢复、200登录页、错误资源、持续异常去重与恢复、截止边界。')
if __name__=='__main__':selftest() if '--selftest' in sys.argv else check()
