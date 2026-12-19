// Public-page checks use a new browser profile and never persist a player's progress.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(process.env.CAMPUS_PLAYWRIGHT||'playwright-core');
async function check(url,blockGitHub,full) {
 const browser=await chromium.launch({executablePath:process.env.CAMPUS_CHROME||'/usr/bin/google-chrome',headless:true,args:['--enable-webgl','--enable-unsafe-swiftshader','--ignore-gpu-blocklist','--no-sandbox']});
 const results=[];
 try {
  for(const [width,height] of (full?[[390,844],[844,390]]:[[390,844]])){
   const ctx=await browser.newContext({viewport:{width,height},hasTouch:true,isMobile:true,deviceScaleFactor:1,serviceWorkers:'block'});
   const errors=[],bad=[],outside=[],hits=new Set(),scores=[];
   await ctx.route('**/*',async route=>{
    let target=new URL(route.request().url());
    if(blockGitHub && (target.hostname.endsWith('.github.io')||target.hostname.endsWith('githubusercontent.com'))){outside.push(target.hostname);return route.abort()}
    if(/^https?:/.test(target.protocol)&&target.origin!==new URL(url).origin)outside.push(target.hostname);
    return route.continue()
   });
   const p=await ctx.newPage();p.setDefaultTimeout(14000);p.on('pageerror',e=>errors.push(e.message));
   p.on('response',r=>{if(r.status()>=400)bad.push(r.status()+' '+new URL(r.url()).pathname);hits.add(new URL(r.url()).pathname)});
   const btn=n=>p.getByRole('button',{name:n,exact:true});
   async function home(){await btn('‹ 校园地图').click();await p.locator('.door').first().waitFor()}
   let resp=await p.goto(url,{waitUntil:'load',timeout:30000});assert.equal(resp.status(),200);assert.equal(new URL(p.url()).origin,new URL(url).origin);
   const doors=await p.locator('.door').allTextContents();assert.equal(doors.length,3);['校园跑酷','校园冒险记','水果切切乐'].forEach((n,i)=>assert(doors[i].includes(n)));
   const robot=await p.locator('.guide').boundingBox();await p.touchscreen.tap(robot.x+robot.width/2,robot.y+robot.height/2);
   await p.locator('[name=q]').fill('什么是机器学习？');await btn('发送').click();await p.getByText(/小智.*从样本中学习规律/).waitFor();
   await btn('帮我优化提示词').click();await p.locator('#optTopic').selectOption({label:'学习计划'});await p.locator('#revision').fill('请作为数学老师，为两周后参加月考的高一学生制定14天数学复习计划。每天不超过40分钟，按日期用表格列出任务、用时和自测题。');await btn('提交五维点评').click();
   const marks=await p.locator('#optScores b').allTextContents();assert.equal(marks.filter(v=>v==='20/20').length,5);await btn('关闭').click();
   let progress=null;
   if(full){
    const race=require(path.resolve(process.env.CAMPUS_RACE)),fruit=require(path.resolve(process.env.CAMPUS_FRUIT));
    for(const g of [0,1,2]){
     await p.locator('.d'+g).tap();assert.equal(await p.locator('.level').count(),10);await p.locator('.level').first().tap();
     if(g===1){for(let i=0;i<2;i++){await p.locator('[onclick="decide(0)"]').tap();await btn(i?'查看结局':'进入下一幕').tap()}}
     else if(g===0){await p.locator('#beginRace').tap();await p.evaluate(fn=>{const act=eval('('+fn+')'),s=run.racer;for(let i=0;i<14000&&!['win','fail'].includes(s.phase);i++){act(s);s.tick(1/60)}},race.toString())}
     else{await p.locator('#launchFruit:enabled').tap();await p.evaluate(fn=>{const act=eval('('+fn+')'),s=run.fruit;for(let i=0;i<5000&&!s.stopped;i++){s.tick(1/60);if(!s.stopped&&i%4===0)act(s)}},fruit.toString())}
     await p.waitForFunction(()=>page==='result');scores.push(await p.evaluate(()=>run.score));await home()
    }
    assert(scores.every(x=>x>=60));await p.reload({waitUntil:'load'});await btn('荣誉大厅').tap();progress=await p.evaluate(()=>totals());assert.equal(progress.done,3);assert(progress.stars>=3);
   }else{await btn('荣誉大厅').tap();assert((await p.locator('h1').innerText()).includes('荣誉'))}
   assert(!errors.length,errors.join(';'));assert(!bad.length,bad.join(';'));assert(!outside.length,outside.join(';'));
   results.push({width,height,doors,scores,progress,feedback:marks.slice(1),resources:hits.size,scriptErrors:errors,httpErrors:bad,outside,githubBlocked:blockGitHub});await ctx.close()
  }
  return results
 }finally{await browser.close()}
}
if(require.main===module)check(process.argv[2],process.argv[3]==='backup',process.argv.includes('--full')).then(r=>console.log(JSON.stringify(r))).catch(e=>{console.error(e.message);process.exit(1)});
