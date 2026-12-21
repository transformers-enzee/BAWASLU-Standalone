"""Frontend contract for saved Captured Posts filters (no provider collection)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def test_captured_sentiment_controls():
    campaign=(ROOT/'frontend/src/components/intel/CampaignPanel.jsx').read_text()
    src=(ROOT/'frontend/src/components/intel/CapturedPostList.jsx').read_text()
    # The standalone Collected Posts tab now owns the controls; the old
    # CampaignPanel inline preview was intentionally removed for officers.
    assert "campaignSection==='posts'&&<CapturedPostList key={selected.id}" in campaign
    assert "const [platform,setPlatform]=useState([]),[sentiment,setSentiment]=useState([]),[sort,setSort]=useState('engagement')" in src
    assert "multi(sentiment.length?" in src
    assert "value={sort} onChange={e=>setSort(e.target.value)}" in src
    assert "visible.map(post=><Post" in src

def test_filters_are_zero_credit_and_reset_per_campaign():
    campaign=(ROOT/'frontend/src/components/intel/CampaignPanel.jsx').read_text()
    src=(ROOT/'frontend/src/components/intel/CapturedPostList.jsx').read_text()
    # Changing campaigns remounts the post list and resets local filter state.
    assert "key={selected.id}" in campaign
    assert "setSentiment([]);setSort('engagement')" in src
    assert "action:'campaignCapturedPosts'" in src
    # Filtering reads saved posts, not the paid provider-collection endpoints.
    assert "action:'campaignCollectPosts'" not in src
    assert "action:'campaignCollectLatestPosts'" not in src
