from app.dania.engine import follow_up_suggestions, _schema, sanitize

def test_dania_suggestions_schema():
    assert "follow_up_suggestions" in _schema()["required"]

def test_dania_suggestions_bounds_and_duplicates():
    values=["What evidence supports this finding?", "what evidence supports this finding?", "How can this finding be verified?", "Which limitations affect this finding?", "What alternative explanations exist?", "What else should we investigate?"]
    assert follow_up_suggestions(values,values[0])==values[2:6]
    assert len(follow_up_suggestions(values))==4

def test_dania_suggestions_invalid_and_legacy():
    assert follow_up_suggestions(None)==[]
    assert follow_up_suggestions("not an array")==[]
    assert follow_up_suggestions([None,42,"Short?","Visit https://example.com?","Read [[FAKE]] now?","<script>bad question?</script>","x"*241+"?"])==[]

def test_dania_suggestions_no_current_evidence():
    raw={"body":"A claim","follow_up_suggestions":["What evidence supports this finding?"]}
    cfg={"question":"Latest developments?","recent":True}
    assert sanitize(raw,[],cfg,"FAILED")["follow_up_suggestions"]==[]
    cfg["recent"]=False
    assert sanitize(raw,[],cfg,"NOT_SELECTED")["follow_up_suggestions"]==raw["follow_up_suggestions"]
    assert sanitize({"body":"Legacy answer"},[],cfg,"NOT_SELECTED")["follow_up_suggestions"]==[]
