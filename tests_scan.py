import unittest, json
from scan import date_range,time_of,parse,merge,record,TODAY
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
 def test_feed(self):
  feed=json.load(open('events.json'));ids=[e['id'] for e in feed['events']];self.assertEqual(len(ids),len(set(ids)));self.assertGreater(len(ids),100)
  for e in feed['events']:self.assertTrue(e['url'].startswith('https://'));self.assertTrue(e['date']<=e['endDate'])
if __name__=='__main__':unittest.main()
