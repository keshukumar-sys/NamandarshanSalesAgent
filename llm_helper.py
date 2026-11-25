# llm_helper.py
# Ek hi jagah se saare Groq model chalenge.
# Pehla fail hua to dusra, dusra fail hua to teesra.

from langchain_groq import ChatGroq
from config import GROQ_API_KEY

# 1st = sabse samajhdar, 2nd = backup, 3rd = sabse zyada limit wala
MODELS = [
    "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile",
    "meta-llama/llama-4-scout-17b-16e-instruct",
]

def _make_llm(model, temperature=0.2, max_tokens=800):
    # gpt-oss ko reasoning_effort chahiye, llama ko nahi
    if "gpt-oss" in model:
        return ChatGroq(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            reasoning_effort="low",
            api_key=GROQ_API_KEY,
            max_retries=0
        )
    else:
        return ChatGroq(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            api_key=GROQ_API_KEY,
            max_retries=0
        )

def get_llm(temperature=0.2, max_tokens=800):
    """Ek LLM dega, jo zinda hoga."""
    last_error = None
    for model in MODELS:
        try:
            llm = _make_llm(model, temperature, max_tokens)
            print(f"[llm_helper] Using model: {model}")
            return llm
        except Exception as e:
            print(f"[llm_helper] {model} fail, next try kar raha hu: {e}")
            last_error = e
            continue
    raise last_error

def invoke_with_fallback(prompt, temperature=0.2, max_tokens=800):
    """
    Prompt bhejega, agar 429 / rate limit aaya to
    khud hi dusre model pe chala jayega.
    """
    last_error = None
    for i, model in enumerate(MODELS):
        try:
            llm = _make_llm(model, temperature, max_tokens)
            result = llm.invoke(prompt)
            print(f"[llm_helper] Answer aaya isse: {model}")
            return result
        except Exception as e:
            err = str(e).lower()
            # Sirf rate limit pe dusra model try karo
            if "429" in err or "rate_limit" in err or "rate limit" in err:
                next_model = MODELS[i+1] if i+1 < len(MODELS) else "koi nahi bacha"
                print(f"[llm_helper] {model} full hai, next model: {next_model}")
                last_error = e
                continue
            # Aur koi error hai to wahi fek do
            raise e
    raise Exception(f"Saare model full hai, 1 min ruk ke try karo. Last error: {last_error}")