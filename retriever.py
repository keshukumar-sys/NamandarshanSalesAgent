import os
import pickle
import streamlit as st
from langchain_community.vectorstores import FAISS

class SimpleEmbeddings:
    def __init__(self):
        # Jo vectorizer humne embedder.py me save kiya tha, usko wapas la rahe hai
        with open("vectorstore/vectorizer.pkl", "rb") as f:
            self.vectorizer = pickle.load(f)

    def embed_documents(self, texts):
        return self.vectorizer.transform(texts).toarray().tolist()

    def embed_query(self, text):
        return self.vectorizer.transform([text]).toarray()[0].tolist()

    def __call__(self, text):
        return self.embed_query(text)

@st.cache_resource
def get_vectorstore():
    embedding_model = SimpleEmbeddings()

    if not os.path.exists("vectorstore/index.faiss"):
        print("⚙️ Vectorstore not found. Building from scratch...")
        from embedder import build_vectorstore
        build_vectorstore()
        print("✅ Vectorstore built successfully.")

    vectorstore = FAISS.load_local(
        "vectorstore",
        embedding_model,
        allow_dangerous_deserialization=True
    )
    return vectorstore

def retrieve_docs(query):
    try:
        vectorstore = get_vectorstore()
        docs = vectorstore.max_marginal_relevance_search(query, k=3, fetch_k=6)
    except Exception as e:
        print(f"[retriever] Vectorstore load failed: {e}")
        return ""

    unique_docs = []
    seen = set()
    for doc in docs:
        content = doc.page_content.strip()
        if content and content not in seen:
            seen.add(content)
            unique_docs.append(content[:800])

    return "\n".join(unique_docs[:3])