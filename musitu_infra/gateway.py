import litellm

class Gateway:
    """Caller supplies only approved configuration; no arbitrary model URLs from user input."""
    def __init__(self, models: dict, timeout: float=30, max_tokens: int=1024):
        if not models or not 0<timeout<=120 or not 1<=max_tokens<=8192:
            raise ValueError("invalid gateway limits")
        self.models = {k:dict(v) for k,v in models.items()}
        self.timeout,self.max_tokens=timeout,max_tokens
    def complete(self, alias: str, messages: list[dict]) -> str:
        if alias not in self.models: raise ValueError("unapproved model")
        cfg = self.models[alias]
        if not cfg.get("model") or set(cfg)-{"model","api_key","api_base"}:
            raise ValueError("invalid provider configuration")
        response = litellm.completion(**cfg,messages=messages,timeout=self.timeout,
            max_tokens=self.max_tokens,num_retries=0,max_retries=0,drop_params=False)
        if not response.choices or response.choices[0].finish_reason not in ("stop","length"):
            raise RuntimeError("model did not return a text completion")
        value=response.choices[0].message.content
        if not isinstance(value,str) or not value.strip(): raise RuntimeError("empty model response")
        return value
