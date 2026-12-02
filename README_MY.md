# HAN AI CLIP FINDER

ဒီ Project က သီးခြား Project အသစ်ဖြစ်ပြီး Cloudflare R2 မသုံးပါ။

## အရေးကြီးသော အသုံးပြုမှုကန့်သတ်ချက်
- လက်ရှိ Version သည် **ကိုယ်ပိုင်/ခွင့်ပြုချက်ရထားသော direct video file URL** (ဥပမာ `.mp4`, `.mov`, `.mkv`) ကိုသာ လက်ခံသည်။
- ပုံမှန် YouTube watch URL ကို downloader ဖြင့် ဆွဲချခြင်း မပါဝင်ပါ။ YouTube Terms နှင့် မူပိုင်ခွင့်ကို လိုက်နာရန်၊ ကိုယ်ပိုင် YouTube video ဖြစ်ပါက မူရင်းဖိုင်ကို ကိုယ်တိုင် host လုပ်ထားသော direct URL ဖြင့်ပေးပါ။
- Copyright အာမခံချက်၊ YouTube Monetization အာမခံချက် မရှိပါ။ ကိုယ်ပိုင် commentary/recap ထည့်ထားခြင်းတစ်ခုတည်းက မူပိုင်ခွင့်ခွင့်ပြုချက်ကို အစားမထိုးပါ။

## Architecture
- `frontend/`: Browser UI
- `worker/`: Cloudflare Worker API proxy; Gemini key ကို browser ထဲမထုတ်ပေးပါ။
- `processor/`: Modal container ထဲတွင် FFmpeg ဖြင့် video/audio chunk processing လုပ်သော Python service
- R2 မသုံးပါ။ Processing ဖိုင်များကို Modal container local ephemeral disk တွင် ယာယီထားပြီး job ပြီးလျှင် ဖျက်သည်။ Download URL သည် job အချိန်ကန့်သတ်ချက်အတွင်းသာ အသုံးပြုနိုင်သည်။

## Deploy အဆင့်တို
### 1) Modal Processor
1. https://modal.com မှ account ဖွင့်ပါ။
2. Modal CLI ကို ကိုယ့်ကွန်ပျူတာတွင် install လုပ်ပြီး `modal setup` လုပ်ပါ။
3. `processor/requirements.txt` install လုပ်ပါ။
4. `processor/modal_app.py` ရှိ `HAN_API_TOKEN` ကို Modal Secret မှ ဖတ်ရန် ပြင်ဆင်ထားပြီးသားဖြစ်သည်။
5. Modal secret ဖန်တီးပါ:
   - `GEMINI_API_KEY` = Google AI Studio key
   - `HAN_API_TOKEN` = ရှည်လျားပြီး ခန့်မှန်းမရသော secret
6. `modal deploy processor/modal_app.py` ဖြင့် deploy လုပ်ပါ။
7. Modal ကပေးသော web endpoint URL ကို မှတ်ထားပါ။

### 2) Cloudflare Worker
1. https://dash.cloudflare.com → Workers & Pages → Create → Worker
2. `worker/index.js` အပြည့်အစုံကို paste လုပ်ပါ။
3. Worker Settings → Variables and Secrets တွင်:
   - `PROCESSOR_URL` = Modal endpoint URL
   - `HAN_API_TOKEN` = Modal secret ထဲက တူညီသော token
4. Save and Deploy လုပ်ပါ။

### 3) Frontend
1. `frontend/index.html` ကို GitHub repository ထဲသို့တင်ပါ။
2. `frontend/config.js` ထဲက `API_BASE` ကို Cloudflare Worker URL ဖြင့်ပြောင်းပါ။
3. GitHub Pages ကို enable လုပ်ပါ။ (Settings → Pages → Deploy from branch → main / root)

## အသုံးပြုရန်
- Tool ကိုဖွင့်ပါ။
- ကိုယ်ပိုင်/ခွင့်ပြုချက်ရထားသော direct video file URL ထည့်ပါ။
- အောက်ပါ rights checkbox ကို အတည်ပြုပါ။
- Analyze ကိုနှိပ်ပါ။
- ရလဒ် Clip တစ်ခုချင်းစီ Download လုပ်ပါ။

## လိုအပ်သော ကုန်ကျစရိတ်/ကန့်သတ်ချက်
Modal, Gemini API နှင့် hosting တို့တွင် free quota, billing, runtime, file-size, model availability ကန့်သတ်ချက်ရှိနိုင်သည်။ ၂ နာရီကျော် video အတွက် အချိန်ကြာနိုင်ပြီး free tier အမြဲတမ်းအခမဲ့ဟု အာမမခံနိုင်ပါ။ ပထမဆုံးစမ်းသပ်မှုကို ၅-၁၀ မိနစ်ခန့်ရှိသော ကိုယ်ပိုင် video ဖြင့်လုပ်ပါ။

## Security
- Gemini API key ကို Cloudflare Worker/Modal Secret ထဲတွင်သာထားပါ။ Frontend ထဲမထည့်ပါနှင့်။
- `HAN_API_TOKEN` ကို မည်သူ့ကိုမျှ မပေးပါနှင့်။
- Public production သုံးမည်ဆိုပါက user authentication, rate limit, abuse protection, retention policy ထပ်ထည့်ပါ။

## အရေးကြီးသော Prototype ကန့်သတ်ချက်များ
- ဤ ZIP သည် စတင်တည်ဆောက်ရန် source package ဖြစ်သည်။ Deploy မလုပ်ရသေးသလို live environment တွင် end-to-end စမ်းသပ်ထားခြင်း မရှိပါ။
- Burmese TTS model/voice availability ကို Google AI Studio project နှင့် region တွင် စမ်းသပ်အတည်ပြုရမည်။ မရနိုင်ပါက အခြား Burmese TTS provider လိုအပ်မည်။
- Modal process memory job state သည် restart/scale ချိန်တွင် မတည်မြဲပါ။ Production deployment အတွက် persistent queue/database နှင့် durable file storage လိုအပ်သည်။ R2 မသုံးလိုသည့် preference ကို လိုက်နာထားသော်လည်း အခြား storage provider ကို သီးခြားရွေးချယ်ရမည်။
- Worker က download response ကို proxy လုပ်ပေးသည်။ ကြီးမားသော output file များအတွက် Cloudflare Worker response/streaming limits ကိုစစ်ဆေးပါ။
- ၂ နာရီကျော်အတွက် Gemini File API upload limit, model context, runtime, Modal execution duration, network bandwidth, cost зэрэг нь သုံးစွဲသည့် account နှင့် model အပေါ်မူတည်သည်။
- အမှန်တကယ် အသုံးမပြုမီ FFmpeg filter, Gemini TTS response format, Burmese output quality, job persistence, timeout တို့ကို စမ်းသပ်ပြီး ပြင်ဆင်ရမည်။
