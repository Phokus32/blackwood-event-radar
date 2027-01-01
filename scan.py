"""Read-only public venue calendar collector. No ticket purchases, no AI, no credentials in feed."""
import argparse, calendar, concurrent.futures, datetime as dt, hashlib, html as html_std, json, re, time, urllib.request, urllib.parse, urllib.robotparser
from pathlib import Path
from lxml import html
BASE=Path(__file__).resolve().parent
AGENT="BlackwoodEventRadar/1.0"
MONTHS={m.lower():i for i in range(1,13) for m in (calendar.month_name[i],calendar.month_abbr[i])}
MONTH=r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
NOW=dt.datetime.now(dt.timezone.utc); TODAY=NOW.date()
def clean(x):
 if not x:return ""
 return " ".join(html_std.unescape(str(x)).split())
def classes(s):return 'contains(concat(" ",normalize-space(@class)," ")," '+s+' ")'
def txt(n,expr):
 v=n.xpath(expr);return clean(v[0].text_content() if v and hasattr(v[0],"text_content") else v[0] if v else "")
def attr(n,expr):return txt(n,expr)
def first(n,cls):return txt(n,'.//*['+classes(cls)+']')
def public_url(value,base):
 if not clean(value):return ""
 try:
  r=urllib.parse.urljoin(base,clean(value));u=urllib.parse.urlsplit(r)
  if u.scheme!="https" or not u.hostname or u.username or u.password or any(c.isspace() for c in u.netloc):return ""
  return urllib.parse.urlunsplit((u.scheme,u.netloc,u.path,u.query,""))
 except:return ""
def img(n):return attr(n,'.//img/@data-src | .//img/@src')
def pick_link(n,path):return attr(n,path)
def time_of(s):
 m=re.search(r'(?<!\d)(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*([ap])\.?m\.?(?![a-z])',s,re.I)
 if m:return f"{int(m[1])%12+(12 if m[3].lower()=='p' else 0):02}:{m[2] or '00'}"
 m=re.search(r'(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)',s)
 return f"{int(m[1]):02}:{m[2]}" if m else ""
def y_for(m,season=False):
 return (TODAY.year if TODAY.month>=7 else TODAY.year-1)+(1 if m<=6 else 0) if season else TODAY.year+(1 if m<TODAY.month-2 else 0)
def mkdate(m,d,y):
 try:return dt.date(int(y),int(m),int(d)).isoformat()
 except:return ""
def date_range(raw,season=False):
 s=clean(raw).replace('–','-').replace('—','-')
 iso=re.findall(r'\b20\d{2}-\d{2}-\d{2}\b',s)
 if iso:return iso[0],iso[-1]
 s=re.sub(r'(?<=\w)\.(?=\s)','',s)
 # Jan 9 / 2027, January 14, 2027, Jan 1-2, Jan 7 - Feb 14, 2027.
 matches=list(re.finditer(r'\b('+MONTH+r')\s+(\d{1,2})(?:\s*[,/]?\s*(20\d{2}))?',s,re.I))
 if not matches:
  m=re.search(r'\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b',s)
  if m:
   date=mkdate(m[1],m[2],int(m[3])+(2000 if len(m[3])==2 else 0));return date,date
  return "",""
 m0=MONTHS[matches[0][1].lower()[:3]];m1=MONTHS[matches[-1][1].lower()[:3]]
 trailing=re.search(r'(20\d{2})\b',s[matches[-1].start():])
 y1=int(matches[-1][3] or (trailing[1] if trailing else y_for(m1,season)))
 y0=int(matches[0][3] or (y1-1 if m0>m1 else y1))
 if len(matches)==1:
  trailing_range=re.search(r'^\s*-\s*(\d{1,2})(?!\d)(?:\s*[,/]?\s*(20\d{2}))?',s[matches[0].end():])
  d1=int(trailing_range[1]) if trailing_range else int(matches[0][2])
  if trailing_range and trailing_range[2]:y0=y1=int(trailing_range[2])
 else:d1=int(matches[-1][2])
 a=mkdate(m0,matches[0][2],y0);b=mkdate(m1,d1,y1);return a,b or a
def money(s):
 if clean(s).lower()=="free":return 0
 m=re.search(r'\$\s*(\d+(?:\.\d{1,2})?)',str(s))
 return float(m[1]) if m else None
def category(title,default):
 s=title.lower()
 if any(x in s for x in ["comedy","comedian","stand-up","stand up","improv"]):return "Comedy"
 if "musical" in s or "broadway" in s:return "Musical"
 if any(x in s for x in ["tribute","concert","rock show","symphony","jazz","orchestra"]):return "Concert"
 if "murder mystery" in s:return "Dinner theater" if default=="Dinner theater" else "Theater"
 return default
def record(v,title,start,end=None,time="",url="",image="",price=None,high=None,ticket="",status="",venue=None,performances=None,detail=""):
 title=clean(title);start=clean(start);end=clean(end or start);url=public_url(url,v["url"])
 if re.match(r"^(closed|private event)\b",title,re.I):return None
 if not title or not re.fullmatch(r"20\d\d-\d\d-\d\d",start) or not end or not url:return None
 try:dt.date.fromisoformat(start);dt.date.fromisoformat(end)
 except:return None
 if end<start or end<TODAY.isoformat() or start>(TODAY+dt.timedelta(days=730)).isoformat():return None
 if price is not None:
  try:price=float(price);price=price if price>=0 else None
  except:price=None
 if high is not None:
  try:high=float(high);high=high if price is not None and high>=price else None
  except:high=None
 canonical=urllib.parse.urlsplit(url);key=canonical.netloc.lower().removeprefix("www.")+canonical.path.rstrip("/")+"?"+canonical.query
 # Preserve performance grouping across repeated listings. URL key is stable even if dates change.
 # For comic profile links, include listing identifier in detail if available.
 id=hashlib.sha256(("radar:"+key+(":"+detail if detail else "")).encode()).hexdigest()[:20]
 return dict(id=id,sourceId=v["id"],title=title,date=start,endDate=end,time=time or "",performances=performances or ([dict(date=start,time=time)] if time else []),venue=clean(venue or v["name"]),city=v["city"],lat=v["lat"],lon=v["lon"],category=category(title,v["category"]),image=public_url(image,v["url"]),price=price,priceMax=high,url=url,ticket=public_url(ticket,v["url"]) or url,status=("Canceled" if re.search(r"\bcancell?ed\b",title,re.I) else clean(status) or "Listed"),checkedAt=NOW.isoformat(),dateRange=end!=start)
def walk(x):
 if isinstance(x,dict):
  yield x
  for val in x.values():yield from walk(val)
 elif isinstance(x,list):
  for val in x:yield from walk(val)
def jsonld(root,v):
 for s in root.xpath('//script[@type="application/ld+json"]/text()'):
  try:obj=json.loads(s)
  except:continue
  for e in walk(obj):
   if not e.get("startDate") or not any(str(t).endswith("Event") for t in ([e.get("@type")] if isinstance(e.get("@type"),str) else e.get("@type",[]))):continue
   start=clean(e["startDate"]);end=clean(e.get("endDate") or start)
   def iso(s):
    m=re.match(r"(20\d{2})-(\d{1,2})-(\d{1,2})(?:[T ](\d{1,2}):(\d{2}))?",s);return (mkdate(m[2],m[3],m[1]),f"{int(m[4]):02}:{m[5]}" if m[4] else "") if m else ("","")
   date,clock=iso(start);enddate,_=iso(end)
   image=e.get("image","");image=image[0] if isinstance(image,list) and image else image
   if isinstance(image,dict):image=image.get("url") or image.get("contentUrl") or ""
   offers=e.get("offers",{});offers=[offers] if isinstance(offers,dict) else offers if isinstance(offers,list) else []
   prices=[o.get("lowPrice",o.get("price")) for o in offers if isinstance(o,dict)]
   prices=[float(str(p).replace("$","")) for p in prices if p is not None and re.fullmatch(r"\$?\d+(\.\d+)?",str(p))]
   high=[o.get("highPrice",o.get("price")) for o in offers if isinstance(o,dict)]
   high=[float(str(p).replace("$","")) for p in high if p is not None and re.fullmatch(r"\$?\d+(\.\d+)?",str(p))]
   ticket=next((o.get("url") for o in offers if isinstance(o,dict) and o.get("url")),"")
   status=str(e.get("eventStatus","")).split("/")[-1].replace("Event","")
   if any("SoldOut" in str(o.get("availability")) for o in offers if isinstance(o,dict)):status="Sold out"
   yield record(v,e.get("name"),date,enddate,clock,e.get("url") or ticket or v["url"],image,min(prices) if prices else None,max(high) if high else None,ticket,status,detail=(clean(e.get("name"))+" "+date if not e.get("url") and not ticket else ""))
def custom(root,v):
 typ=v["adapter"]
 if typ=="schauer":
  for n in root.xpath('//p[.//a[contains(@href,"event_internal")]]'):
   links=n.xpath('.//a[contains(@href,"event_internal")]');a=links[0];title=clean(''.join(x.text_content() for x in links if x.get('href')==a.get('href')));perf=[]
   for line in n.xpath('./br/following-sibling::text()'):
    start,_=date_range(line,True)
    if not start:continue
    clocks=re.findall(r'\d{1,2}:\d{2}\s*[ap]m',line,re.I)
    perf.extend(dict(date=start,time=time_of(c)) for c in clocks or [""])
   if perf:
    dates=sorted(p["date"] for p in perf);yield record(v,title,dates[0],dates[-1],perf[0]["time"],a.get("href"),performances=perf)
 elif typ=="rave":
  for n in root.xpath('//article['+classes("concert-tile")+']'):
   raw=first(n,"rv-home-ev-longdate");a,b=date_range(raw);title=first(n,"rv-home-ev-primary")
   yield record(v,title,a,b,time_of(raw),pick_link(n,'.//a[contains(@href,"concert_details")]/@href'),img(n),status=first(n,"rv-home-tixbar"))
 elif typ=="sunset":
  for n in root.xpath('//article['+classes("tcms_production")+']'):
   a,b=date_range(first(n,"dateRange"));title=txt(n,'.//h2/a')
   yield record(v,title,a,b,url=pick_link(n,'.//h2/a/@href'),image=img(n))
 elif typ=="fireside":
  for n in root.xpath('//tr[.//h3/a]'):
   a,b=date_range(txt(n,'.//strong'));yield record(v,txt(n,'.//h3/a'),a,b,url=pick_link(n,'.//h3/a/@href'),image=img(n))
 elif typ=="waukesha":
  for n in root.xpath('//div['+classes("wp_theatre_prod")+']'):
   a,b=date_range(first(n,"wp_theatre_prod_dates"));yield record(v,first(n,"wp_theatre_prod_title"),a,b,url=pick_link(n,'.//*['+classes("wp_theatre_prod_title")+']/a/@href'),image=img(n))
 elif typ=="marcus":
  for n in root.xpath('//div[@class="event"][.//h4[@class="title"]]'):
   a,b=date_range(first(n,"date"),True);yield record(v,first(n,"title"),a,b,url=pick_link(n,'.//a[contains(@href,"/event/")]/@href'),image=attr(n,'.//*[@data-back]/@data-back'))
 elif typ=="rep":
  for n in root.xpath('//a['+classes("event-item")+']'):
   a,b=date_range(first(n,"event-item__date"),True);yield record(v,first(n,"event-item__title"),a,b,url=n.get("href"),image=img(n),venue=v["name"]+(" · "+first(n,"event-item__venue") if first(n,"event-item__venue") else ""))
 elif typ=="pabst":
  for n in root.xpath('//div['+classes("eventItem")+']'):
   raw=attr(n,'.//div['+classes("date")+']/@aria-label') or first(n,"date")
   a,b=date_range(raw);title=txt(n,'.//h3['+classes("title")+']')
   yield record(v,title,a,b,url=pick_link(n,'.//h3['+classes("title")+']/a/@href'),image=img(n),ticket=pick_link(n,'.//a['+classes("tickets")+']/@href'),venue=first(n,"location") or v["name"])
 elif typ in {"square","lakecountry"}:
  for n in root.xpath('//article['+classes("eventlist-event--upcoming")+']'):
   dates=n.xpath('.//time['+classes("event-date")+']/@datetime')
   if not dates:continue
   clock=txt(n,'.//time['+classes("event-time-24hr-start")+']') or txt(n,'.//time['+classes("event-time-24hr")+']')
   yield record(v,first(n,"eventlist-title"),dates[0],dates[-1],time_of(clock),pick_link(n,'.//a['+classes("eventlist-title-link")+']/@href'),img(n))
 elif typ=="capitol":
  for n in root.xpath('//article['+classes("summary-mc_event")+']'):
   raw=first(n,"dates");a,b=date_range(raw);yield record(v,first(n,"entry-title"),a,b,time_of(raw),pick_link(n,'.//h2/a/@href'),img(n),ticket=pick_link(n,'.//a[starts-with(@id,"purchase-")]/@href'))
 elif typ=="cactus":
  for n in root.xpath('//article['+classes("eventEntry")+']'):
   a,b=date_range(first(n,"eventDate"));style=attr(n,'.//*['+classes("eventThumb")+']/@style');m=re.search(r'url\(([^)]+)\)',style)
   yield record(v,first(n,"eventTitle"),a,b,time_of(first(n,"eventTime")),pick_link(n,'.//h2/a/@href'),m[1] if m else "",money(first(n,"eventPrice")))
 elif typ=="improv":
  for n in root.xpath('//a['+classes("item")+'][.//h3][.//dt]'):
   month=txt(n,'.//dt');day=txt(n,'.//dd/text()');a,b=date_range(month+" "+day)
   yield record(v,txt(n,'.//h3'),a,b,time_of(first(n,"times")),n.get("href"),attr(n,'.//*[@data-src]/@data-src'),status=first(n,"status"),detail=n.get("id",""))
 elif typ=="shank":
  for n in root.xpath('//div['+classes("event-wrap")+']/div['+classes("event")+']'):
   link=pick_link(n,'.//a['+classes("details")+']/@href');raw=attr(n,'.//a['+classes("details")+']/@aria-label')
   a,b=date_range(raw);title=txt(n,'./div[1]');clock=time_of(txt(n,'./div[2]'))
   prices=[float(x) for x in re.findall(r"\$\s*(\d+(?:\.\d{1,2})?)",txt(n,'./div[3]'))]
   yield record(v,title,a,b,clock,link,price=min(prices) if prices else None,high=max(prices) if prices else None)
 elif typ=="comedysportz":
  for n in root.xpath('//div['+classes("event-content")+']'):
   title=txt(n,'.//h2');start=first(n,"atc_date_start");date=start[:10];clock=start[11:16];desc=first(n,"atc_description")
   m=re.search(r"Tickets are (\$\s*\d+(?:\.\d{1,2})?)",desc,re.I)
   url=pick_link(n,'.//a[contains(@href,"simpletix.com")]/@href') or v["url"]
   yield record(v,title,date,time=clock,url=url,image=img(n),price=money(m[1]) if m else None,detail=title)
 elif typ=="fpc":
  for n in root.xpath('//article['+classes("event-card")+']'):
   title=first(n,"event-title");a,b=date_range(first(n,"event-date"));raw=first(n,"event-times")
   m=re.search(r"Show:\s*(.*)",raw,re.I);clock=time_of(m[1]) if m else ""
   venueclass={"majestic":"tm_venues-majestic-theatre","sylvee":"tm_venues-the-sylvee","orpheum":"tm_venues-orpheum-theater"}.get(v["id"])
   if venueclass and any(x.startswith("tm_venues-") for x in n.get("class","").split()) and venueclass not in n.get("class","").split():continue
   r=record(v,title,a,b,clock,pick_link(n,'.//*['+classes("event-title")+']/a/@href'),img(n),ticket=pick_link(n,'.//*['+classes("event-link")+']/a/@href'),status="Postponed" if "MOVED TO" in title.upper() else "")
   if r:
    if "tm_classifications-comedy" in n.get("class",""):r["category"]="Comedy"
    yield r
 elif typ=="festivalstage":
  for n in root.xpath('//div['+classes("eventItem")+'][.//h2[@class="eventName"]]'):
   title=txt(n,'.//h2');raw=txt(n,'.//h3');a,b=date_range(raw);clock=time_of(raw)
   ticket=pick_link(n,'.//a[contains(@href,"ticketmaster.com/event/")]/@href')
   if ticket.startswith("http://www.ticketmaster.com/"):ticket="https://"+ticket[7:]
   if ticket:yield record(v,title,a,b,clock,ticket,img(n),ticket=ticket)
 elif typ=="cedarburg":
  for n in root.xpath('//div['+classes("ba-blog-post")+']'):
   vals=[clean(x.text_content()) for x in n.xpath('.//*['+classes("ba-blog-post-field-value")+']')]
   idx=next((i for i,t in enumerate(vals) if t.startswith("Presented by:")),None)
   if idx is None or idx+1>=len(vals):continue
   title=vals[idx+1];raw=next((t for t in vals[idx+2:] if re.match(r"^"+MONTH+r"\s+\d{1,2}",t,re.I)),"");a,b=date_range(raw,True)
   link=pick_link(n,'.//a[@aria-label]/@href');ticket=pick_link(n,'.//a[normalize-space(.)="TICKETS"]/@href')
   r=record(v,title,a,b,time_of(raw),link,img(n),price=0 if "FREE" in vals else None,ticket=ticket)
   if r:yield r
 elif typ=="wilson":
  for n in root.xpath('//figure['+classes("image-linked")+'][.//a[contains(@href,"/calendar/")]]'):
   title=" ".join(clean(t) for t in n.xpath('.//*['+classes("image-title")+']//text()') if clean(t));raw=first(n,"image-subtitle");a,b=date_range(raw,True)
   clocks=[time_of(t) for t in re.findall(r"\d{1,2}(?::\d{2})?\s*[ap]m",raw,re.I)]
   yield record(v,title,a,b,clocks[0] if clocks else "",pick_link(n,'.//a[contains(@href,"/calendar/")]/@href'),img(n),performances=[dict(date=a,time=t) for t in clocks if t])
 elif typ=="nextact":
  for n in root.xpath('//div['+classes("show-card")+']'):
   a,b=date_range(first(n,"tb-fields-and-text"),True);title=first(n,"show-card-title");style=attr(n,'.//*['+classes("show-poster")+']/@style');m=re.search(r'url\(([^)]+)\)',style)
   image=m[1].replace("http://nextact.org/","https://nextact.org/") if m else ""
   yield record(v,title,a,b,url=pick_link(n,'.//h2/a/@href'),image=image)
 elif typ=="renaissance":
  for n in root.xpath('//div['+classes("pp-infobox")+'][.//h4 and .//h3]'):
   title=first(n,"pp-infobox-title");a,b=date_range(txt(n,'.//h3'),True)
   link=next((x.get("href") for x in root.xpath('//a[contains(@href,"/shows/")]') if clean(x.text_content()).lower()==title.lower()),"")
   yield record(v,title,a,b,url=link)
 elif typ=="weill":
  for n in root.xpath('//*[@id="events-all"]//*['+classes("event-h-card")+']'):
   vals=[clean(x.text_content()) for x in n.xpath('.//*['+classes("date-time-wrapper")+']/*')]
   raw=" ".join(vals).split("•",1);a,b=date_range(raw[0]);clock=time_of(raw[1]) if len(raw)>1 else ""
   cat=first(n,"overline")
   if cat=="Movie":continue
   title=txt(n,'.//h2')
   r=record(v,title,a,b,clock if a==b else "",pick_link(n,'.//a[normalize-space(.)="Details"]/@href'),img(n),ticket=pick_link(n,'.//a[normalize-space(.)="Tickets"]/@href'))
   if r:
    if re.search(r"\bmusical\b",first(n,"body-copy-2"),re.I):r["category"]="Musical"
    elif cat=="Live Music" and r["category"]!="Comedy":r["category"]="Concert"
    yield r
 elif typ=="young":
  for n in root.xpath('//div['+classes("event-2-item")+'][.//h3]'):
   vals=[clean(x.text_content()) for x in n.xpath('.//*['+classes("datetimeblock")+']/*')]
   if not vals:continue
   a,b=date_range(vals[0]);title=txt(n,'.//h3')
   r=record(v,title,a,b,time_of(vals[1]) if len(vals)>1 else "",pick_link(n,'.//a[normalize-space(.)="View Details"]/@href'),img(n),ticket=pick_link(n,'.//a[normalize-space(.)="Buy Tickets"]/@href'))
   if r:
    if re.search(r"\bmusical\b",first(n,"events-description-holder"),re.I):r["category"]="Musical"
    yield r
 elif typ=="skylight":
  for n in root.xpath('//article['+classes("show-card")+']'):
   a,b=date_range(first(n,"dates"),True);yield record(v,first(n,"heading"),a,b,url=pick_link(n,'.//a['+classes("outline")+']/@href'),image=img(n),ticket=pick_link(n,'.//a[@target="_blank"]/@href'))
def parse(raw,v):
 root=html.fromstring(raw)
 rows=[x for x in jsonld(root,v) if x]
 rows.extend(x for x in custom(root,v) if x)
 if v["id"]=="oshkosharena":
  rows=[x for x in rows if not re.search(r"\b(?:Wisconsin Herd|Wisconsin Aviators|farmer.?s markets?|pet expo|basketball)\b",x["title"],re.I)]
 if v["id"]=="oshkosharena":
  for x in rows:
   if "Jim Gaffigan" in x["title"]:x["category"]="Comedy"
 return rows
def enrich(r,raw,v):
 root=html.fromstring(raw)
 if not r["image"]:
  value=attr(root,'//meta[@property="og:image"]/@content').replace(" .","." ).replace(".org /",".org/")
  r["image"]=public_url(value,r["url"])
 if v["adapter"]=="schauer":
  link=attr(root,'//a[contains(@href,"purchase.schauercenter.org/EventAvailability")]/@href')
  if (ticket:=public_url(link,r["url"])):r["ticket"]=ticket
 elif v["adapter"]=="rave":
  for just in root.xpath('//script[@type="application/ld+json"]/text()'):
   try: e=json.loads(just)
   except:continue
   if e.get("@type")!="Event":continue
   m=re.match(r"(20\d{2})-(\d{1,2})-(\d{1,2})T(\d{1,2}):(\d{2})",e.get("startDate",""))
   if m and mkdate(m[2],m[3],m[1])==r["date"]:
    r["time"]=f"{int(m[4]):02}:{m[5]}";r["performances"]=[dict(date=r["date"],time=r["time"])]
   offer=e.get("offers",{})
   if isinstance(offer,dict):
    if (p:=money(offer.get("price",""))) is not None:r["price"]=p;r["priceCheckedAt"]=NOW.isoformat()
    if (link:=public_url(offer.get("url",""),r["url"])):r["ticket"]=link
 elif v["adapter"]=="sunset":
  for el in root.xpath('//strong[contains(text(),"Adult") and contains(text(),"$")]'):
   if (p:=money(el.text_content())) is not None:r["price"]=p;r["priceCheckedAt"]=NOW.isoformat();r["priceNote"]="Adult base price; fees may apply";break
 elif v["adapter"]=="lakecountry":
  perf=[]
  for el in root.xpath('//p[.//strong[contains(translate(normalize-space(.),"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"),"performance dates and times")]]'):
   for line in el.xpath('./br/following-sibling::text()'):
    t=clean(line);m=re.match(r"^(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+("+MONTH+r")\.?\s+(\d{1,2})",t,re.I)
    clock=time_of(t)
    if not m or not clock:continue
    for yr in range(int(r["date"][:4]),int(r["endDate"][:4])+1):
     date=mkdate(MONTHS[m[1].lower()[:3]],m[2],yr)
     if date and r["date"]<=date<=r["endDate"]:perf.append(dict(date=date,time=clock))
  if perf:
   r["performances"]=sorted([dict(x) for x in {tuple(sorted(p.items())) for p in perf}],key=lambda x:(x["date"],x["time"]))
   r["time"]=r["performances"][0]["time"]
  link=attr(root,'//a[contains(@href,"arts-people.com/index.php?show=") and contains(translate(normalize-space(.),"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"),"purchase tickets")]/@href')
  if (ticket:=public_url(link,r["url"])):r["ticket"]=ticket
 elif v["adapter"]=="weill":
  prices=[]
  for el in root.xpath('//*[contains(@class,"event-details-rich-text")]//li'):
   t=clean(el.text_content())
   if re.match(r"^Tier\s+\d+:",t,re.I) and (p:=money(t)) is not None:prices.append(p)
  if prices:r.update(price=min(prices),priceMax=max(prices),priceCheckedAt=NOW.isoformat(),priceNote="Published ticket tiers; fees may apply")
  perf=[]
  for el in root.xpath('//*[contains(@class,"event-details-rich-text")]//li'):
   t=clean(el.text_content())
   if not re.match(r"^(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+"+MONTH+r"\.?\s+\d{1,2}\s+at\s+",t,re.I):continue
   d,_=date_range(t);clock=time_of(t)
   if d and clock and r["date"]<=d<=r["endDate"]:perf.append(dict(date=d,time=clock))
  if perf:r.update(performances=sorted(perf,key=lambda x:(x["date"],x["time"])),time=sorted(perf,key=lambda x:(x["date"],x["time"]))[0]["time"])
 elif v["adapter"]=="young":
  for el in root.xpath('//h4'):
   if clean(el.text_content()).lower().startswith("tickets start at"):
    p=money(clean(el.getparent().text_content()))
    if p is not None:r.update(price=p,priceCheckedAt=NOW.isoformat(),priceNote="Published starting price; fees may apply")
    break
 elif v["adapter"]=="fireside":
  values=[money(x.text_content()) for x in root.xpath('//td[contains(text(),"$")]')]
  values=[x for x in values if x is not None]
  if values:r["price"]=min(values);r["priceMax"]=max(values);r["priceNote"]="Published dinner + show schedule, see venue for fees and package";r["priceCheckedAt"]=NOW.isoformat()
 return r
def merge(rows):
 out={}
 for r in rows:
  id=r["id"]
  if id not in out:out[id]=r;continue
  old=out[id]
  old["date"]=min(old["date"],r["date"]);old["endDate"]=max(old["endDate"],r["endDate"])
  old["dateRange"]=old["date"]!=old["endDate"]
  old["performances"]=sorted([dict(t) for t in {tuple(sorted(p.items())) for p in old["performances"]+r["performances"]}],key=lambda p:(p["date"],p["time"]))
  for key in ["image","time","price","priceMax"]:
   if old.get(key) in (None,"") and r.get(key) not in (None,""):old[key]=r[key]
  if old["ticket"]==old["url"] and r["ticket"]!=r["url"]:old["ticket"]=r["ticket"]
 return sorted(out.values(),key=lambda x:(x["date"],x["time"],x["title"]))
def get(url,accept="text/html,application/xhtml+xml"):
 request=urllib.request.Request(url,headers={"User-Agent":AGENT,"Accept":accept})
 with urllib.request.urlopen(request,timeout=15) as r:
  if r.status!=200:raise ValueError("HTTP "+str(r.status))
  return r.read(12000000)
def allowed(url):
 # Check published robots rules; 404 means no robots file. On server errors, defer.
 u=urllib.parse.urlsplit(url);rp=urllib.robotparser.RobotFileParser()
 try:rp.parse(get(u.scheme+"://"+u.netloc+"/robots.txt","text/plain,*/*;q=0.8").decode(errors="replace").splitlines())
 except urllib.error.HTTPError as e:
  if e.code in (404,410):return True
  return False
 except:return False
 return rp.can_fetch(AGENT,url)
def next_calendar_page(raw,v,url):
 root=html.fromstring(raw)
 if v["adapter"]=="shank":
  link=attr(root,'//*[contains(@class,"calendar")]/*['+classes("header")+']/a[last()]/@href')
 elif v["adapter"]=="weill":
  link=attr(root,'//*[@id="events-all"]//a['+classes("w-pagination-next")+']/@href')
 else:
  # Explicit public calendar next links observed for Tribe/WordPress calendars.
  link=attr(root,'//a['+classes("tribe-events-c-nav__next")+' and @href]/@href')
  if not link:link=attr(root,'//a['+classes("nextpostslink")+' and @href]/@href')
  if not link and v["id"] in {"bend","foxcities","thrasher","barrymore","cactus","skylight","oshkosharena"}:
   link=attr(root,'//link[@rel="next"]/@href | //a[@rel="next"]/@href')
 nxt=public_url(link,url)
 if not nxt:return ""
 if urllib.parse.urlsplit(nxt).netloc.lower().removeprefix("www.")!=urllib.parse.urlsplit(v["url"]).netloc.lower().removeprefix("www."):return ""
 return nxt
def has_unparsed_more(raw,v):
 root=html.fromstring(raw)
 return bool(root.xpath('//button[contains(@class,"eventList__showMore")]')) if v["adapter"]=="pabst" else False
def scan(v,probes=None):
 rows=[];pages=0;partial=""
 try:
  if probes:
   p=Path(probes)/(v["id"]+".html")
   if not p.exists():raise ValueError("Source not retrieved")
   raw=p.read_bytes()
  else:
   if not allowed(v["url"]):raise ValueError("Robots rules or robots endpoint unavailable")
   raw=get(v["url"])
  rows=parse(raw,v);pages=1;url=v["url"];seen={url}
  limit=6 if v["adapter"]=="shank" else 10
  while (nxt:=next_calendar_page(raw,v,url)):
   if probes:partial="Additional calendar pages not included in probe";break
   if pages>=limit:partial=f"Calendar has more pages after {pages} scanned";break
   if nxt in seen:partial="Calendar next link repeated";break
   if not allowed(nxt):partial="Further calendar pages unavailable under published access rules";break
   seen.add(nxt);url=nxt
   try:raw=get(url);new=parse(raw,v)
   except Exception as e:partial="A later calendar page failed: "+clean(str(e))[:80];break
   pages+=1
   fresh_ids={r["id"] for r in rows}
   rows.extend(new)
   if not any(r["id"] not in fresh_ids for r in new) and v["adapter"]!="shank":
    if next_calendar_page(raw,v,url):partial="A later page returned no new upcoming records; remaining coverage unknown"
    break
  if has_unparsed_more(raw,v):partial="Calendar has a more-events control not yet connected"
  rows=merge(rows)
  if not rows:raise ValueError("No upcoming records parsed; calendar may need a dedicated adapter")
  return v["id"],rows,dict(status="partial" if partial else "checked",checkedAt=NOW.isoformat(),count=len(rows),pages=pages,message=partial or f"Public calendar scanned ({pages} page{'s' if pages!=1 else ''}); completeness not guaranteed")
 except Exception as e:return v["id"],merge(rows),dict(status="partial" if rows else "needs review",checkedAt=NOW.isoformat(),count=len(merge(rows)),pages=pages,message=clean(str(e))[:150])
def main():
 arg=argparse.ArgumentParser();arg.add_argument("--probes");arg.add_argument("--enrich",type=int,default=0);args=arg.parse_args()
 venues=json.loads((BASE/"venues.json").read_text());feed=BASE/"events.json"
 old=json.loads(feed.read_text()) if feed.exists() else {"events":[]}
 old_by={v["id"]:[x for x in old["events"] if x.get("sourceId")==v["id"] and x.get("endDate",x.get("date",""))>=TODAY.isoformat()] for v in venues}
 rows=[];sources={}
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
  for id,items,status in pool.map(lambda v:scan(v,args.probes),venues):
   if status["status"]!="checked" and old_by[id]:
    fresh_ids={x["id"] for x in items};retained=[dict(x,stale=True) for x in old_by[id] if x["id"] not in fresh_ids];items=items+retained
    if retained:status["message"]+=f"; retained {len(retained)} previous listings"
   rows.extend(items);sources[id]=status
   print(id,len(items),status["status"],flush=True)
 combined=merge(rows);byid={v["id"]:v for v in venues};old_id={e["id"]:e for e in old["events"]}
 for r in combined:
  prev=old_id.get(r["id"],{})
  if prev.get("url")==r["url"]:
   for k in ("image","time","price","priceMax","priceNote","priceCheckedAt"):
    if r.get(k) in (None,"") and prev.get(k) not in (None,""):r[k]=prev[k]
   if len(r["performances"])<len(prev.get("performances",[])) and r["date"]==prev.get("date") and r["endDate"]==prev.get("endDate"):r["performances"]=prev["performances"]
   if r["ticket"]==r["url"] and prev.get("ticket") and prev["ticket"]!=prev["url"]:r["ticket"]=prev["ticket"]
   r["detailCheckedAt"]=prev.get("detailCheckedAt")
 # Only visit specific known venue pages for detail; never scan ticketing checkout.
 if args.enrich:
  candidates=[r for r in combined if byid[r["sourceId"]]["adapter"] in {"schauer","rave","sunset","fireside","weill","young","lakecountry"} and not r.get("stale")]
  candidates.sort(key=lambda r:(bool(r.get("detailCheckedAt")),r.get("detailCheckedAt") or "",r["date"]))
  def detail(r):
   try:
    if not allowed(r["url"]):return
    enrich(r,get(r["url"]),byid[r["sourceId"]]);r["detailCheckedAt"]=NOW.isoformat()
   except:pass
  with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(detail,candidates[:args.enrich]))
 data=dict(version=1,generatedAt=NOW.isoformat(),events=combined,sources=sources)
 feed.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":"))+"\n")
 print("TOTAL",len(data["events"]),sum(s["status"]=="checked" for s in sources.values()),"sources")
if __name__=="__main__":main()
