from modules.clustering import Link,reconcile,aggregate,pair_scores,intervals
from modules.matching import Candidate,Settings,segment_text
from .helpers import roundtrip


def test_min_vs_mean():
    # A and C each differ from B in distinct positions. Pairwise links are valid.
    texts={"A":"xxcdefghij\n","B":"abcdefghij\n","C":"abcdeyyhij\n"}
    segments={s:segment_text(t)[1] for s,t in texts.items()}
    links=[Link("A","B",Candidate((0,),(0,),.8,6.4,10)),
           Link("B","C",Candidate((0,),(0,),.8,6.4,10))]
    for mode,n in [("min",2),("mean",1)]:
        clusters,_,rejected=reconcile(segments,list(texts),links,Settings(min_similarity=.7),mode)
        assert len(clusters)==n
        assert bool(rejected)==(mode=="min")
    m=roundtrip(*texts.values(),settings=Settings(min_similarity=.7),cluster_similarity_mode="mean")
    assert len(m["passages"])==1
    assert any("Mean accepted weak pair" in note for p in m["passages"] for note in p["review"])


def test_gap_not_filled():
    texts={"A":"long similar paragraph\nother\nlong similar paragraph\n","B":"long similar paragraph\n"}
    seg={s:segment_text(t)[1] for s,t in texts.items()}
    links=[Link("A","B",Candidate((0,),(0,),1,30,30)),Link("A","B",Candidate((2,),(0,),1,20,20))]
    clusters,_,rejected=reconcile(seg,list(texts),links,Settings(),"mean")
    assert len(clusters)==3 and "noncontiguous" in rejected[0][1]


def test_split_join_cluster():
    a="The first half of a recognizable paragraph. The second half contains distinctive details.\n"
    b="The first half of a recognizable paragraph.\nThe second half contains distinctive details.\n"
    c=a.replace("details","detail")
    m=roundtrip(a,b,c)
    assert len(m["passages"])==1
    assert m["passages"][0]["line_counts"]=={"A":1,"B":2,"C":1}
