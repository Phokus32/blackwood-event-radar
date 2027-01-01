import unittest, json
from scan import date_range,time_of,parse,merge,record,enrich,next_calendar_page,has_unparsed_more,scan,TODAY
from datetime import timedelta
V={"id":"demo","name":"Venue","city":"Hartford, WI","lat":43.3,"lon":-88.4,"category":"Theater","url":"https://example.org/events","adapter":"jsonld"}
class Tests(unittest.TestCase):
 def test_dates(self):
  self.assertEqual(date_range("January 14, 2027 - January 31, 2027"),("2027-01-14","2027-01-31"))
  self.assertEqual(date_range("Jan 12 - 14 / 2027"),("2027-01-12","2027-01-14"))
  self.assertEqual(time_of("7:30pm"),"19:30")
 def test_jsonld(self):
  future=(TODAY+timedelta(days=1)).isoformat()
  obj={"@type":"Event","name":"Real show","startDate":future+"T19:30:00-06:00","endDate":future+"T21:30:00-06:00","url":"https://example.org/show","offers":{"price":20,"url":"https://example.org/tickets"}}
  data='<script type="application/ld+json">'+json.dumps(obj)+'</script>'
  rows=parse(data.encode(),V)
  self.assertEqual(len(rows),1);self.assertEqual(rows[0]["price"],20);self.assertEqual(rows[0]["time"],"19:30")
  self.assertEqual(len(merge(rows+rows)),1)
  no_offer=record(V,"No ticket link",future,url="https://example.org/individual-show");self.assertEqual(no_offer["ticket"],no_offer["url"]);self.assertEqual(no_offer["image"],"")
  canceled=record(V,"CANCELED – Show",future,url="https://example.org/individual-show",status="Scheduled");self.assertEqual(canceled["status"],"Canceled")
 def test_filter(self):
  old=(TODAY-timedelta(days=1)).isoformat();future=(TODAY+timedelta(days=1)).isoformat()
  self.assertIsNone(record(V,"Past show",old,url="https://example.org/show"))
  self.assertIsNone(record(V,"Closed for private event",future,url="https://example.org/show"))
  self.assertIsNone(record(V,"Invalid link",future,url="javascript:alert(1)"))
 def test_venue_webflow(self):
  d=TODAY+timedelta(days=7);date=d.strftime("%b %d, %Y")
  weill=dict(V,adapter="weill")
  data=f"""<meta charset="utf-8"><div id="events-all"><div class="event-h-card"><h2>The Book of Mormon</h2><div class="date-time-wrapper"><div>{date}</div><div>•</div><div>7pm</div></div><div class="body-copy-2">A musical</div><a href="/event/book">Details</a><a href="https://example.org/tickets">Tickets</a></div></div>"""
  r=parse(data.encode(),weill)[0];self.assertEqual(r["date"],d.isoformat());self.assertEqual(r["time"],"19:00");self.assertEqual(r["category"],"Musical")
  detail="""<div class="event-details-rich-text"><ul><li>Tier 1: $145 +fees</li><li>Tier 4: $75 +fees</li></ul></div>"""
  enrich(r,detail.encode(),weill);self.assertEqual((r["price"],r["priceMax"]),(75,145))
  young=dict(V,adapter="young")
  data=f"""<div class="event-2-item"><div class="datetimeblock"><div>{date}</div><div>2 p.m.</div></div><h3>The Book of Mormon</h3><a href="/event/book">View Details</a><a href="https://example.org/tickets">Buy Tickets</a></div>"""
  r=parse(data.encode(),young)[0];self.assertEqual(r["time"],"14:00")
  enrich(r,b'<div><h4>TICKETS START AT:</h4><div>$<span>45</span></div></div>',young);self.assertEqual(r["price"],45)
 def test_full_calendar_and_lake_country(self):
  d=TODAY+timedelta(days=10);d2=d+timedelta(days=1)
  rave=dict(V,adapter="rave")
  raw=f'<article class="concert-tile"><span class="rv-home-ev-primary">Eluveitie</span><span class="rv-home-ev-longdate">{d.strftime("%B %d, %Y")} at 8pm</span><a href="/concert_details.asp?id=8453">Details</a></article>'
  r=parse(raw.encode(),rave)[0];self.assertEqual(r["title"],"Eluveitie");self.assertEqual(r["time"],"20:00")
  lc=dict(V,adapter="lakecountry")
  r=record(lc,"Radium Girls",d.isoformat(),d2.isoformat(),"19:30","/upcomingshows/radium-girls")
  raw=f'<p><strong>Performance Dates and Times:</strong><br>{d.strftime("%A, %B %d")}, 7:30pm<br>{d2.strftime("%A, %B %d")}, 2:00pm</p><a href="https://app.arts-people.com/index.php?show=348508">Purchase Tickets</a>'
  enrich(r,raw.encode(),lc);self.assertEqual(len(r["performances"]),2);self.assertEqual(r["performances"][1]["time"],"14:00");self.assertIn("348508",r["ticket"])
 def test_schauer_nested_anchor(self):
  d=TODAY+timedelta(days=2);v=dict(V,adapter="schauer")
  raw=f'<p><u><a href="/event_internal.php?id=3">The Rat Pack</a></u><br><em>Presented by Example</em><br>{d.strftime("%B %d, %Y")} | 7:00 pm</p><p><u><a href="/event_internal.php?id=4">M</a></u><a href="/event_internal.php?id=4">ade in America</a><br>{d.strftime("%B %d, %Y")} | 7:00 pm</p>'
  rows=parse(raw.encode(),v);self.assertEqual([r["title"] for r in rows],["The Rat Pack","Made in America"]);self.assertEqual(rows[0]["time"],"19:00")
 def test_fpc_doors_show(self):
  d=TODAY+timedelta(days=2);v=dict(V,adapter="fpc",id="sylvee")
  raw=f'<article class="event-card tm_venues-the-sylvee"><div class="event-title"><a href="/event/test/">Concert</a></div><div class="event-date">{d.strftime("%B %d, %Y")}</div><div class="event-times">Doors: 6:00 pm | Show: 7:30 pm</div></article>'
  self.assertEqual(parse(raw.encode(),v)[0]["time"],"19:30")
 def test_pagination_and_partial(self):
  v=dict(V,id="bend",adapter="jsonld")
  raw=b'<a class="tribe-events-c-nav__next" href="/events/page/2/">More Events</a>'
  self.assertEqual(next_calendar_page(raw,v,v["url"]),"https://example.org/events/page/2/")
  self.assertEqual(next_calendar_page(b'<link rel="next" href="https://unrelated.example/events/">',v,v["url"]),"")
  pabst=dict(V,adapter="pabst")
  self.assertTrue(has_unparsed_more(b'<button class="eventList__showMore">More Events</button>',pabst))
  from unittest.mock import patch
  d=(TODAY+timedelta(days=1)).isoformat()
  def page(n):
   obj={"@type":"Event","name":f"Show {n}","startDate":d,"url":f"https://example.org/show/{n}"}
   return ('<script type="application/ld+json">'+json.dumps(obj)+'</script>'+('<a class="tribe-events-c-nav__next" href="/events/page/2/">More Events</a>' if n==1 else '')).encode()
  with patch("scan.allowed",return_value=True),patch("scan.get",side_effect=[page(1),page(2)]):
   _,rows,status=scan(v);self.assertEqual(len(rows),2);self.assertEqual(status["pages"],2)
  with patch("scan.allowed",return_value=True),patch("scan.get",side_effect=[page(1),ValueError("failed")]):
   _,rows,status=scan(v);self.assertEqual(len(rows),1);self.assertEqual(status["status"],"partial")
 def test_community_feed_crosscheck(self):
  import community
  d=(TODAY+timedelta(days=2)).isoformat();compact=d.replace("-","")
  v=dict(V,wiTheaterNames=["Demo Theater"])
  ics=("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nCATEGORIES:Performance\r\nSUMMARY:Demo Show — Demo Theater\r\nDTSTART:"+compact+"T010000Z\r\nDTEND:"+compact+"T030000Z\r\nURL:https://wisconsintheater.com/productions/demo/demo-show\r\nDESCRIPTION:Tickets: https://example.org/ticket/#/specific\r\nLOCATION:Demo Theater, Hartford\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nCATEGORIES:Audition\r\nSUMMARY:Auditions — Demo Theater\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n").encode()
  groups=community.load(ics,[v]);self.assertEqual(len(groups["demo"]),1)
  r=groups["demo"][0];self.assertEqual(r["date"],(TODAY+timedelta(days=1)).isoformat());self.assertEqual(r["communitySource"],"Wisconsin Theater");self.assertTrue(r["ticket"].endswith("#/specific"))
  official=record(v,"Demo Show",r["date"],url="https://example.org/official")
  rows=community.apply([official],{"demo":{"status":"checked","message":"direct"}},groups,[v]);self.assertEqual(len(rows),1);self.assertEqual(rows[0]["url"],official["url"])
 def test_feed(self):
  feed=json.load(open('events.json'));ids=[e['id'] for e in feed['events']];self.assertEqual(len(ids),len(set(ids)));self.assertGreater(len(ids),100)
  for e in feed['events']:self.assertTrue(e['url'].startswith('https://'));self.assertTrue(e['date']<=e['endDate'])
if __name__=='__main__':unittest.main()
