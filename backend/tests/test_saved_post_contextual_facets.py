"""Deterministic tests for contextual collected-post facet counts.

No social collection, AI calls, schema mutation, or external service.
"""
from app.saved_post_facets import FIELDS, parse_filters, matches, new_counters, accumulate_contextual, facet_payload


def sample(*,candidate,province,verified=False,engagement=0):
    meta={key:[] for key in FIELDS}
    meta.update({
        'candidate':[candidate],
        'province':[province],
        'regency':[],
        'verified_provinces':[province] if verified else [],
        'verified_regencies':[],
        'location_confidence':['verified' if verified else 'mentioned'],
        'platform':['tiktok'],
        'sentiment':['unclassified'],
        'metrics':{'engagement_total':engagement},
        'hashtags':[],
    })
    return meta


def test_selecting_jawa_tengah_recomputes_candidate_counts():
    posts=[
        sample(candidate='Sugiono',province='Jawa Barat',engagement=50),
        sample(candidate='Prabowo Subianto',province='Jawa Tengah',engagement=12),
        sample(candidate='Prabowo Subianto',province='Jawa Tengah',engagement=4),
    ]
    filters=parse_filters({'province':['Jawa Tengah']})
    counters=new_counters()
    for post in posts:accumulate_contextual(counters,post,filters)
    facets=facet_payload(counters)
    names={row['value']:row['count'] for row in facets['candidate']}
    assert names=={'Prabowo Subianto':2}
    assert not matches(posts[0],filters)
    assert sum(matches(post,filters) for post in posts)==2


def test_cross_selected_candidate_province_are_intersections_not_global_counts():
    posts=[
        sample(candidate='Sugiono',province='Jawa Barat'),
        sample(candidate='Prabowo Subianto',province='Jawa Tengah'),
    ]
    filters=parse_filters({'candidate':['Sugiono'],'province':['Jawa Tengah']})
    counters=new_counters()
    for post in posts:accumulate_contextual(counters,post,filters)
    result=facet_payload(counters)
    # Nothing matches both; candidate choices are constrained by Jawa Tengah.
    # Province choices are constrained by Sugiono.
    assert not any(matches(post,filters) for post in posts)
    assert result['candidate']==[{'value':'Prabowo Subianto','count':1}]
    assert result['province']==[{'value':'Jawa Barat','count':1}]
    assert result['sentiment']==[]


def test_verified_location_never_counts_unverified_text_mention():
    posts=[
        sample(candidate='Sugiono',province='Jawa Tengah'),
        sample(candidate='Prabowo Subianto',province='Jawa Tengah',verified=True),
    ]
    filters=parse_filters({'location_confidence':['verified']})
    counters=new_counters()
    for post in posts:accumulate_contextual(counters,post,filters)
    provinces={x['value']:x['count'] for x in facet_payload(counters)['province']}
    assert provinces=={'Jawa Tengah':1}
    assert matches(posts[1],filters) and not matches(posts[0],filters)


def test_multi_choice_same_field_uses_or_while_other_fields_use_and():
    posts=[
        sample(candidate='Sugiono',province='Jawa Tengah'),
        sample(candidate='Prabowo Subianto',province='Jawa Tengah'),
        sample(candidate='Other',province='Bali'),
    ]
    filters=parse_filters({'province':['Jawa Tengah'],'candidate':['Sugiono','Prabowo Subianto']})
    assert sum(matches(post,filters) for post in posts)==2
