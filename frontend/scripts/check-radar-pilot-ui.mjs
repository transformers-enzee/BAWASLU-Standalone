import {readFileSync} from 'node:fs';import assert from 'node:assert/strict';const s=readFileSync('src/pages/SmartRadar.jsx','utf8');assert.match(s,/CommandCentreLanding/);
assert.doesNotMatch(s,/briefing-no-print flex gap-2/);
const legacy=readFileSync('src/pages/SmartRadarLegacy.jsx','utf8');
assert.match(legacy,/smart-radar-v6_2\.html/);assert.doesNotMatch(s,/inbox-radar-feed|inbox-campaigns|campaign_id|Intelligence Inbox evidence feed/);console.log('HTML-faithful default Command Centre and preserved V6.2 legacy');
