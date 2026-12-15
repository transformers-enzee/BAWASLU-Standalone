"""Bounded, deterministic examples of RAW posts across dates and platforms.

Feeds the on-demand descriptive briefing, not a population-level classifier.
All examples are already authorization- and dashboard-filtered upstream.
"""
import hashlib
from collections import defaultdict


def _score(value):
    return int(hashlib.sha256(str(value).encode('utf-8')).hexdigest()[:12],16)


class RawInsightSampler:
    def __init__(self):
        self.by_day = defaultdict(dict)
        self.by_platform = defaultdict(dict)
        self.top_engagement = {}

    def observe(self, *, result_id, platform, day, text, url, engagement=0):
        day = str(day or '')
        text = ' '.join(str(text or '').split())[:700]
        rid = str(result_id or '')
        if len(day)!=10 or not text or not rid.isdigit():
            return
        platform = str(platform or 'unknown').strip().lower()[:40]
        record = {'id':rid,'platform':platform,'date':day,
                  'text_content':text,'canonical_url':str(url or '')[:1600]}
        score = _score(rid)
        # A stable, hash-selected raw excerpt per date/platform prevents
        # a high-volume source or a database fetch order dominating samples.
        old = self.by_day[day].get(platform)
        if old is None or score < _score(old['id']):
            self.by_day[day][platform] = record
        choices = self.by_platform[platform]
        for name,key in (('earliest',lambda r:r['date']),
                         ('latest',lambda r:r['date'])):
            prior=choices.get(name)
            if prior is None or (key(record)<key(prior) if name=='earliest' else key(record)>key(prior)):
                choices[name]=record
        prior=choices.get('hash')
        if prior is None or score<_score(prior['id']):choices['hash']=record
        if engagement>0:
            prior=self.top_engagement.get(platform)
            if prior is None or (engagement, -score)>(prior[0],-_score(prior[1]['id'])):
                self.top_engagement[platform]=(int(engagement),record)

    def choose(self, daily_counts, limit=24):
        days=sorted(self.by_day)
        if not days:return []
        counts = daily_counts or {}
        median=days[len(days)//2]
        peaks=sorted(days,key=lambda d:(-int(counts.get(d) or 0),d))[:4]
        largest_jumps=sorted(days[1:],key=lambda d:-(int(counts.get(d) or 0)-
            int(counts.get(days[days.index(d)-1]) or 0)))[:2]
        chosen_days=list(dict.fromkeys([days[0],median,days[-1],*peaks,*largest_jumps]))
        output=[];used=set()
        def accept(row):
            if row and row['id'] not in used and len(output)<limit:
                used.add(row['id']);output.append(row)
        for day in chosen_days:
            for platform in sorted(self.by_day[day]):
                accept(self.by_day[day][platform])
        # Ensure nonpeak dates and smaller platforms remain visible.
        for platform in sorted(self.by_platform):
            choices=self.by_platform[platform]
            for name in ('earliest','latest','hash'):
                accept(choices.get(name))
            if platform in self.top_engagement:
                accept(self.top_engagement[platform][1])
        return output[:limit]
