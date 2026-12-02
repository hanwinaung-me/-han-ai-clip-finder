const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type"
};
const reply=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{"Content-Type":"application/json",...cors}});
export default {
 async fetch(request,env){
  const url=new URL(request.url);
  if(request.method==="OPTIONS") return new Response(null,{headers:cors});
  if(!env.PROCESSOR_URL||!env.HAN_API_TOKEN) return reply({error:"Worker Secrets မပြည့်စုံပါ။"},500);
  const path=url.pathname;
  if(path==="/api/health") return reply({app:"HAN AI CLIP FINDER",status:"online"});
  if(path==="/api/jobs" && request.method==="POST"){
    let body;try{body=await request.json()}catch{return reply({error:"JSON body မမှန်ပါ။"},400)}
    if(body.rights_confirmed!==true) return reply({error:"Video အသုံးပြုခွင့် အတည်ပြုရန်လိုသည်။"},400);
    if(typeof body.video_url!=="string" || !/^https:\/\//i.test(body.video_url)) return reply({error:"HTTPS direct video URL လိုအပ်သည်။"},400);
    const target=new URL(body.video_url);
    if(["youtube.com","www.youtube.com","youtu.be","m.youtube.com"].includes(target.hostname.toLowerCase()))
      return reply({error:"YouTube watch URL ကို ဤ version က တိုက်ရိုက် download မလုပ်ပါ။ ကိုယ်ပိုင်/ခွင့်ပြုထားသော video ၏ direct media URL ကို အသုံးပြုပါ။"},400);
    const r=await fetch(env.PROCESSOR_URL.replace(/\/$/,"")+"/jobs",{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+env.HAN_API_TOKEN},body:JSON.stringify({video_url:body.video_url,max_clips:Math.min(20,Math.max(1,Number(body.max_clips)||12))})});
    const text=await r.text();return new Response(text,{status:r.status,headers:{"Content-Type":"application/json",...cors}});
  }
  const match=path.match(/^\/api\/jobs\/([A-Za-z0-9_-]+)$/);
  if(match&&request.method==="GET"){
    const r=await fetch(env.PROCESSOR_URL.replace(/\/$/,"")+"/jobs/"+match[1],{headers:{"Authorization":"Bearer "+env.HAN_API_TOKEN}});
    const text=await r.text();
    if(!r.ok) return new Response(text,{status:r.status,headers:{"Content-Type":"application/json",...cors}});
    let data; try { data=JSON.parse(text); } catch { return reply({error:"Processor response မမှန်ပါ။"},502); }
    if(Array.isArray(data.clips)) data.clips=data.clips.map(c=>({...c,download_url:`${url.origin}/api/download/${match[1]}/${encodeURIComponent(c.file)}`}));
    return reply(data);
  }
  const dl=path.match(/^\/api\/download\/([A-Za-z0-9_-]+)\/([A-Za-z0-9_.-]+)$/);
  if(dl && request.method==="GET"){
    const r=await fetch(env.PROCESSOR_URL.replace(/\/$/,"")+"/download/"+dl[1]+"/"+encodeURIComponent(dl[2]));
    return new Response(r.body,{status:r.status,headers:{"Content-Type":r.headers.get("Content-Type")||"video/mp4","Content-Disposition":r.headers.get("Content-Disposition")||'attachment; filename="han-clip.mp4"',...cors}});
  }
  return reply({error:"Not found"},404);
 }
};
