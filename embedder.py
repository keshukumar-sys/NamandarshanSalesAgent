# embedder.py - NO DOWNLOAD VERSION
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from data_loader import load_data
from sklearn.feature_extraction.text import TfidfVectorizer
import numpy as np
import pickle
import os

# Ye Hugging Face ki jagah kaam karega, bina download ke
class SimpleEmbeddings:
    def __init__(self):
        self.vectorizer = TfidfVectorizer(max_features=384)
        self.fitted = False

    def embed_documents(self, texts):
        if not self.fitted:
            vectors = self.vectorizer.fit_transform(texts).toarray()
            self.fitted = True
        else:
            vectors = self.vectorizer.transform(texts).toarray()
        # FAISS ko list chahiye
        return vectors.tolist()

    def embed_query(self, text):
        vec = self.vectorizer.transform([text]).toarray()[0]
        return vec.tolist()

    # FAISS ke liye ye function chahiye
    def __call__(self, text):
        return self.embed_query(text)

def build_vectorstore():
    print("📥 Loading data from MongoDB...")
    texts = load_data()
    print(f"📄 Got {len(texts)} texts from MongoDB")

    if not texts or len(texts) == 0:
        print("❌ STOP: MongoDB se 0 texts aaye.")
        return None

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50
    )
    docs = splitter.create_documents(texts)
    print(f"✂️ Made {len(docs)} chunks")

    embedding_model = SimpleEmbeddings()

    vectorstore = FAISS.from_documents(docs, embedding_model)
    vectorstore.save_local("vectorstore")

    # Vectorizer ko bhi save karo taaki baad me query kar sake
    with open("vectorstore/vectorizer.pkl", "wb") as f:
        pickle.dump(embedding_model.vectorizer, f)

    print(f"✅ Successfully built FAISS index with {len(docs)} chunks.")
    return vectorstore

if __name__ == "__main__":
    build_vectorstore()