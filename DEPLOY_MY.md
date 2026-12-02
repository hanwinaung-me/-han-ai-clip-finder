# Modal Deploy မှတ်ချက်

1. `modal setup`
2. `modal secret create han-clip-secrets GEMINI_API_KEY=... HAN_API_TOKEN=...`
3. `modal deploy modal_app.py`

Deploy ပြီး Modal Dashboard မှာ `fastapi_app` web endpoint ကိုယူပါ။ Endpoint က `/jobs` နှင့် `/jobs/{id}` ကို ပေးသည်။

မှတ်ချက်: ဒီ starter implementation သည် job state ကို process memory ထဲထားသည်။ Container restart/scale ဖြစ်လျှင် job state ပျောက်နိုင်သည်။ Production အတွက် durable queue/database နှင့် object storage တစ်ခု လိုအပ်မည်။ ဤအချက်ကြောင့် production-ready/အမြဲတမ်းအသုံးပြုနိုင်သည်ဟု မဆိုလိုပါ။
