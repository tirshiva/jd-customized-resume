# LLM Integration Guide

Resume AI now supports flexible LLM and embedding provider selection. You can choose between cloud-based APIs (OpenAI, Azure) or run local models (Ollama).

## Quick Start

### 1. OpenAI (Default - Cloud-based)

Set your environment variables in `.env`:

```env
LLM_PROVIDER=openai
EMBEDDING_PROVIDER=openai
OPENAI_API_KEY=sk-your-key-here
OPENAI_MODEL=gpt-4.1-mini
EMBEDDING_MODEL=text-embedding-3-small
```

**Pros:**
- High-quality models (GPT-4, GPT-3.5)
- Reliable and well-tested
- Good for production use

**Cons:**
- Requires API key and ongoing costs
- Data sent to OpenAI servers
- Rate limiting

---

### 2. Azure OpenAI (Enterprise)

For enterprise deployments with Azure OpenAI Service:

```env
LLM_PROVIDER=azure
EMBEDDING_PROVIDER=azure
AZURE_API_KEY=your-api-key
AZURE_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_DEPLOYMENT=your-gpt4-deployment-name
AZURE_EMBEDDING_DEPLOYMENT=your-embedding-deployment-name
AZURE_API_VERSION=2024-02-15-preview
```

**Pros:**
- Enterprise security and compliance
- Private deployments
- Azure integration
- Same models as OpenAI

**Cons:**
- Requires Azure subscription
- Additional setup complexity
- Cost considerations

---

### 3. Ollama (Local - Open-source)

Run LLMs locally without sending data to cloud services:

1. **Install Ollama**: https://ollama.ai

2. **Download a model** (first time only):
   ```bash
   ollama pull mistral
   ollama pull nomic-embed-text
   ```

3. **Start Ollama server**:
   ```bash
   ollama serve
   ```
   Runs on `http://localhost:11434` by default

4. **Configure Resume AI**:
   ```env
   LLM_PROVIDER=ollama
   EMBEDDING_PROVIDER=ollama
   OLLAMA_BASE_URL=http://localhost:11434
   OLLAMA_MODEL=mistral
   OLLAMA_EMBEDDING_MODEL=nomic-embed-text
   ```

**Pros:**
- Completely local - zero data leakage
- No API costs
- Works offline
- Privacy-first approach
- Good for development/testing

**Cons:**
- Slower than cloud APIs
- Requires local GPU (for speed) or CPU
- Lower quality than commercial models
- Memory intensive

**Recommended Models:**

For Mistral/Llama users:
- **Chat**: `mistral`, `neural-chat`, `orca-mini`
- **Embeddings**: `nomic-embed-text`, `mxbai-embed-large`

Examples:
```bash
# Download models
ollama pull mistral
ollama pull nomic-embed-text

# Then use in .env:
# OLLAMA_MODEL=mistral
# OLLAMA_EMBEDDING_MODEL=nomic-embed-text
```

---

## Architecture

### Provider Abstraction

All LLM interactions go through abstract base classes:

```
app/llm/
├── base.py                 # Abstract LLMProvider & EmbeddingProvider
├── factory.py              # Provider factory (create_llm_provider, create_embedding_provider)
└── providers/
    ├── openai.py           # OpenAI implementation
    ├── azure.py            # Azure OpenAI implementation
    └── ollama.py           # Ollama implementation
```

### Usage in Code

**Agents and Services** initialize providers via the factory:

```python
from app.llm import create_llm_provider
from app.config import Settings

# In ResumeAgentOrchestrator.__init__:
settings = Settings()
self.llm = create_llm_provider(
    settings.llm_provider,
    openai_api_key=settings.openai_api_key,
    openai_model=settings.openai_model,
)

# Use provider
response = await self.llm.generate(
    prompt="Your prompt here",
    system="Optional system message",
    temperature=0.7
)

# Or for JSON responses
json_response = await self.llm.generate_json(prompt="...", system="...")
```

### Fallback Behavior

- If no provider is configured or initialization fails, the system falls back to **mock responses**
- Allows the app to run without LLM (useful for testing)
- Deterministic mock embeddings provide consistent behavior

---

## Configuration

### Environment Variables

```env
# Provider Selection
LLM_PROVIDER=openai|azure|ollama
EMBEDDING_PROVIDER=openai|azure|ollama

# OpenAI
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
EMBEDDING_MODEL=text-embedding-3-small

# Azure
AZURE_API_KEY=
AZURE_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_DEPLOYMENT=deployment-name
AZURE_EMBEDDING_DEPLOYMENT=embedding-deployment-name
AZURE_API_VERSION=2024-02-15-preview

# Ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=mistral
OLLAMA_EMBEDDING_MODEL=nomic-embed-text

# RAG
RAG_TOP_K=8
```

### Config File

See [backend/app/config.py](backend/app/config.py) for all configuration options with defaults.

---

## Comparison Matrix

| Feature | OpenAI | Azure OpenAI | Ollama |
|---------|--------|--------------|--------|
| **Cost** | Pay per API call | Pay per deployment/token | Free (local) |
| **Privacy** | Cloud-based | Cloud-based (private) | Local only |
| **Quality** | Very High | Very High | Good-Medium |
| **Speed** | Fast | Fast | Slow-Medium* |
| **Setup** | API key | Azure setup | Download + run |
| **Offline** | No | No | Yes |
| **Enterprise** | Yes | Yes (preferred) | Yes (internal) |
| **Rate Limits** | Yes | Yes | No |

*Speed depends on GPU availability

---

## Troubleshooting

### OpenAI

```
Error: openai_api_key is required for OpenAI provider
```
→ Set `OPENAI_API_KEY` in `.env`

### Azure

```
Error: azure_api_key, azure_endpoint, and azure_deployment are required
```
→ Set all three: `AZURE_API_KEY`, `AZURE_ENDPOINT`, `AZURE_DEPLOYMENT`

### Ollama

```
Error: connection refused at http://localhost:11434
```
→ Start Ollama: `ollama serve`

```
Error: model not found: mistral
```
→ Pull the model: `ollama pull mistral`

```
Error: Failed to parse JSON from Ollama response
```
→ Ollama models sometimes struggle with JSON. Try a larger model: `ollama pull neural-chat`

---

## Performance Tips

### For Speed
- **Cloud API**: Use OpenAI/Azure with `gpt-3.5-turbo` if speed is critical
- **Local**: Enable GPU acceleration for Ollama (`ollama GPU`)

### For Cost
- **Local**: Run Ollama locally (no API costs)
- **Cloud**: Use `gpt-3.5-turbo` instead of `gpt-4`
- **Batch**: Use embeddings caching (future enhancement)

### For Privacy
- **Local**: Use Ollama exclusively
- **Enterprise**: Use Azure OpenAI with private endpoints

---

## Adding a New Provider

To add a new LLM provider (e.g., Anthropic Claude, Hugging Face):

1. **Create a new provider file** (`backend/app/llm/providers/your_provider.py`):

```python
from app.llm.base import LLMProvider, EmbeddingProvider

class YourProvider(LLMProvider):
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model
    
    async def generate(self, prompt, system=None, temperature=0.7, max_tokens=4096, **kwargs):
        # Your implementation
        pass
    
    async def generate_json(self, prompt, system=None, temperature=0.0, max_tokens=4096, **kwargs):
        # Your implementation
        pass
```

2. **Update factory** (`backend/app/llm/factory.py`):

```python
elif provider_type == "your_provider":
    return YourProvider(api_key=kwargs.get("your_api_key"), model=kwargs.get("your_model"))
```

3. **Add config** (`backend/app/config.py`):

```python
your_api_key: str = ""
your_model: str = "default-model"
```

4. **Test it**:

```python
from app.llm import create_llm_provider

provider = create_llm_provider("your_provider", your_api_key="...", your_model="...")
response = await provider.generate("test prompt")
```

---

## See Also

- [OpenAI API Docs](https://platform.openai.com/docs)
- [Azure OpenAI Docs](https://learn.microsoft.com/en-us/azure/cognitive-services/openai/)
- [Ollama Documentation](https://github.com/ollama/ollama)
