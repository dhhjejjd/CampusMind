"""Run inside the deployed image before admitting AI traffic. Reports names and shapes only."""
import argparse
import base64
import os

def main():
    p=argparse.ArgumentParser()
    p.add_argument("feature",choices=["face","knowledge","all"])
    args=p.parse_args()
    import backends as be
    if args.feature in ("face","all"):
        import face
        assert len(base64.b64decode(os.environ["FACE_AES_KEY"],validate=True))==32
        recognizer,pad=face.models()
        assert "recognition" in recognizer.models and "detection" in recognizer.models
        assert pad.get_inputs()[0].shape[-3:]==[3,128,128]
        be.collection(be.FACES,512)
        print("PASS recognition models, PAD input contract, vault key, face collection")
    if args.feature in ("knowledge","all"):
        import graph_rag
        from redis import Redis
        from content import chunks
        assert Redis.from_url("redis://redis:6379").ping()
        assert graph_rag.run("RETURN 1 AS alive")[0]["alive"]==1
        vec=be.encode(["校园活动"])[0]
        be.collection(be.DOCS,len(vec))
        score=be.reranker().predict([("校园","校园活动")])
        assert len(score)==1
        assert be.generate("只回答 OK。","连通性检测").strip()
        print("PASS Redis, Neo4j, embedding, reranker, Qdrant and generator")

if __name__=="__main__":main()
