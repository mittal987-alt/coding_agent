from __future__ import annotations

import logging

from app.bootstrap.container import ApplicationContainer, ServiceContainer
from app.coding.config.settings import Settings
from app.llm.cache import LLMCache
from app.llm.manager import LLMManager
from app.llm.prompts import PromptBuilder, PromptRegistry
from app.llm.registry import LLMRegistry
from app.llm.router import LLMRouter
from app.llm.tokenizer import Tokenizer, ModelInfo
from app.indexers.index_builder import IndexBuilder
from app.retrieval.vector_retriever import KeywordVectorRetriever
from app.memory.manager import MemoryManager
from app.llm.providers import (
    AnthropicProvider,
    GeminiProvider,
    MistralProvider,
    OllamaProvider,
    OpenAIProvider,
    OpenRouterProvider,
)

logger = logging.getLogger(__name__)


class _InMemoryMemoryStore:
    def __init__(self):
        self.documents = {}

    async def create(self, document):
        self.documents[document.id] = document

    async def update(self, document):
        self.documents[document.id] = document

    async def delete(self, memory_id):
        self.documents.pop(memory_id, None)

    async def get(self, memory_id):
        return self.documents.get(memory_id)

    async def exists(self, memory_id):
        return memory_id in self.documents


class _InMemoryVectorStore:
    async def upsert(self, document, embedding):
        return None

    async def delete(self, memory_id):
        return None


class _HashEmbeddingProvider:
    name = "local-hash"
    dimension = 8

    async def embed(self, text):
        import hashlib

        digest = hashlib.sha256(text.encode("utf-8")).digest()
        return [value / 255 for value in digest[: self.dimension]]


class _EmptyMemoryRetriever:
    async def search(self, query):
        return []


def build_memory_manager() -> MemoryManager:
    from app.memory.embeddings import EmbeddingService

    return MemoryManager(
        store=_InMemoryMemoryStore(),
        vector_store=_InMemoryVectorStore(),
        embeddings=EmbeddingService(_HashEmbeddingProvider()),
        retriever=_EmptyMemoryRetriever(),
    )


def register_pipeline_services(container) -> None:
    for name, service in (
        ("repository_manager", IndexBuilder()),
        ("vector_retriever", KeywordVectorRetriever()),
        ("memory_manager", build_memory_manager()),
    ):
        if not (hasattr(container, "exists") and container.exists(name)):
            container.register(name, service)


def _cloud_default_model(settings) -> str:
    """Return a cloud model when local models are disabled, even with stale env vars."""
    configured = getattr(settings, "DEFAULT_LLM", "gpt-4o-mini")
    local_markers = ("ollama", "qwen", "llama", "deepseek", "codellama")
    if not getattr(settings, "ENABLE_LOCAL_MODELS", False) and any(
        marker in configured.lower() for marker in local_markers
    ):
        return "gpt-4o-mini"
    return configured


# ================================================================
# initialize_providers — used by startup.py with ApplicationContainer
# ================================================================

def initialize_providers(container: ApplicationContainer) -> None:
    """
    Initialize LLM Providers based on available config and register
    them into the ApplicationContainer.
    """

    if container.settings.OPENAI_API_KEY:
        try:
            openai_provider = OpenAIProvider(
                api_key=container.settings.OPENAI_API_KEY,
                model="gpt-4o",
            )
            container.llm_registry.register(openai_provider)
        except Exception as e:
            logger.error(f"Failed to initialize OpenAIProvider: {e}")

    if container.settings.ANTHROPIC_API_KEY:
        try:
            anthropic_provider = AnthropicProvider(
                api_key=container.settings.ANTHROPIC_API_KEY,
            )
            container.llm_registry.register(anthropic_provider)
        except Exception as e:
            logger.error(f"Failed to initialize AnthropicProvider: {e}")

    if container.settings.GEMINI_API_KEY:
        try:
            gemini_provider = GeminiProvider(
                api_key=container.settings.GEMINI_API_KEY,
            )
            container.llm_registry.register(gemini_provider)
        except Exception as e:
            logger.error(f"Failed to initialize GeminiProvider: {e}")

    if container.settings.MISTRAL_API_KEY:
        try:
            mistral_provider = MistralProvider(
                api_key=container.settings.MISTRAL_API_KEY,
            )
            container.llm_registry.register(mistral_provider)
        except Exception as e:
            logger.error(f"Failed to initialize MistralProvider: {e}")

    if container.settings.ENABLE_LOCAL_MODELS and getattr(container.settings, "OLLAMA_HOST", None):
        try:
            ollama_provider = OllamaProvider(
                model=getattr(container.settings, "DEFAULT_LLM", "llama3"),
                base_url=container.settings.OLLAMA_HOST,
            )
            container.llm_registry.register(ollama_provider)
        except Exception as e:
            logger.error(f"Failed to initialize OllamaProvider: {e}")

    # Set default provider
    default_llm = _cloud_default_model(container.settings)
    if default_llm and default_llm in container.llm_registry.providers():
        container.llm_registry.set_default(default_llm)

    # Setup LLM Manager
    default_model_info = ModelInfo(
        name=default_llm,
        context_window=128000,
        max_output_tokens=4096,
    )
    tokenizer = Tokenizer(model=default_model_info)

    container.llm_manager = LLMManager(
        registry=container.llm_registry,
        router=container.llm_router,
        tokenizer=tokenizer,
        prompt_builder=container.prompt_builder,
    )
    from app.llm.langchain_adapter import LLMManagerChatModel

    container.register(
        "llm_chat",
        LLMManagerChatModel(
            container.llm_manager,
            model_name=default_llm or "gpt-4o-mini",
        ),
    )
    register_pipeline_services(container)


# ================================================================
# register_services — used by bootstrap_application with ServiceContainer
# ================================================================

def register_services(
    container: ServiceContainer,
) -> None:
    """
    Register every application service.
    """

    register_settings(container)
    register_llm(container)
    register_memory(container)
    register_workspace(container)
    register_tools(container)
    register_agents(container)
    register_pipeline_services(container)


def register_settings(
    container: ServiceContainer,
) -> None:
    settings = Settings()
    container.register("settings", settings)


def register_llm(
    container: ServiceContainer,
) -> None:
    settings: Settings = container.resolve("settings")

    registry = LLMRegistry()
    router = LLMRouter(registry=registry)
    cache = LLMCache()
    prompt_registry = PromptRegistry()
    prompts = PromptBuilder(registry=prompt_registry)
    tokenizer = Tokenizer()

    if settings.OPENAI_API_KEY:
        try:
            registry.register(
                OpenAIProvider(
                    api_key=settings.OPENAI_API_KEY,
                    model="gpt-4o",
                )
            )
        except Exception as e:
            logger.error(f"Failed to register OpenAIProvider: {e}")

    if settings.ANTHROPIC_API_KEY:
        try:
            registry.register(
                AnthropicProvider(
                    api_key=settings.ANTHROPIC_API_KEY,
                )
            )
        except Exception as e:
            logger.error(f"Failed to register AnthropicProvider: {e}")

    if settings.GEMINI_API_KEY:
        try:
            registry.register(
                GeminiProvider(
                    api_key=settings.GEMINI_API_KEY,
                )
            )
        except Exception as e:
            logger.error(f"Failed to register GeminiProvider: {e}")

    if settings.MISTRAL_API_KEY:
        try:
            registry.register(
                MistralProvider(
                    api_key=settings.MISTRAL_API_KEY,
                )
            )
        except Exception as e:
            logger.error(f"Failed to register MistralProvider: {e}")

    if getattr(settings, "ENABLE_LOCAL_MODELS", False) and settings.OLLAMA_HOST:
        try:
            registry.register(
                OllamaProvider(
                    model="llama3",
                    base_url=settings.OLLAMA_HOST,
                )
            )
        except Exception as e:
            logger.error(f"Failed to register OllamaProvider: {e}")

    if getattr(settings, "OPENROUTER_API_KEY", None):
        try:
            registry.register(
                OpenRouterProvider(
                    api_key=settings.OPENROUTER_API_KEY,
                )
            )
        except Exception as e:
            logger.error(f"Failed to register OpenRouterProvider: {e}")

    manager = LLMManager(
        registry=registry,
        router=router,
        tokenizer=tokenizer,
        prompt_builder=prompts,
        cache=cache,
    )

    container.register("llm_registry", registry)
    container.register("llm_router", router)
    container.register("llm_manager", manager)
    from app.llm.langchain_adapter import LLMManagerChatModel

    container.register(
        "llm_chat",
        LLMManagerChatModel(manager, model_name=settings.DEFAULT_LLM),
    )
    container.register("llm_cache", cache)
    container.register("tokenizer", tokenizer)
    container.register("prompt_builder", prompts)


def register_memory(
    container: ServiceContainer,
) -> None:
    container.register("memory_manager", build_memory_manager())


def register_workspace(
    container: ServiceContainer,
) -> None:
    return None


def register_tools(
    container: ServiceContainer,
) -> None:
    # TODO: Initialize tool registry
    pass


def register_agents(
    container: ServiceContainer,
) -> None:
    # TODO:
    # Register Planner
    # Register Coding Agent
    # Register Reviewer
    # Register Debugger
    # Register Test Agent
    pass