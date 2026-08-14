from __future__ import annotations

import importlib.util
from importlib.machinery import ModuleSpec
import sys
import types
from dataclasses import dataclass


def _ensure_module(name: str) -> types.ModuleType:
    module = sys.modules.get(name)
    if module is not None:
        return module
    module = types.ModuleType(name)
    sys.modules[name] = module
    return module


def _install_openai_stubs() -> None:
    try:
        import openai  # type: ignore
    except ModuleNotFoundError:
        openai = _ensure_module("openai")
        setattr(openai, "ChatCompletion", type("ChatCompletion", (), {"create": staticmethod(lambda *_a, **_k: None)}))
        setattr(openai, "OpenAI", type("OpenAI", (), {}))


def _install_langchain_openai_stubs() -> None:
    try:
        import langchain_openai  # type: ignore
    except ModuleNotFoundError:
        module = _ensure_module("langchain_openai")

        class _Base:
            def __init__(self, *args, **kwargs) -> None:
                self.args = args
                self.kwargs = kwargs

            def invoke(self, *_args, **_kwargs):
                return None

            def embed_documents(self, _texts):
                return []

            def embed_query(self, _text):
                return []

        setattr(module, "ChatOpenAI", _Base)
        setattr(module, "AzureChatOpenAI", _Base)
        setattr(module, "AzureOpenAIEmbeddings", _Base)
        setattr(module, "OpenAIEmbeddings", _Base)


def _install_azure_stubs() -> None:
    try:
        import azure.ai.inference  # type: ignore
        import azure.core.credentials  # type: ignore
    except ModuleNotFoundError:
        _ensure_module("azure")
        _ensure_module("azure.ai")
        inference_module = _ensure_module("azure.ai.inference")
        inference_models_module = _ensure_module("azure.ai.inference.models")
        core_module = _ensure_module("azure.core")
        credentials_module = _ensure_module("azure.core.credentials")

        setattr(inference_module, "ChatCompletionsClient", type("ChatCompletionsClient", (), {}))
        setattr(credentials_module, "AzureKeyCredential", type("AzureKeyCredential", (), {}))
        setattr(inference_models_module, "SystemMessage", type("SystemMessage", (), {}))
        setattr(inference_models_module, "UserMessage", type("UserMessage", (), {}))
        setattr(core_module, "credentials", credentials_module)


def _install_langchain_core_stubs() -> None:
    try:
        import langchain_core.documents  # type: ignore
        import langchain_core.embeddings  # type: ignore
    except ModuleNotFoundError:
        _ensure_module("langchain_core")
        documents_module = _ensure_module("langchain_core.documents")
        embeddings_module = _ensure_module("langchain_core.embeddings")

        @dataclass
        class Document:
            page_content: str

        class Embeddings:
            def embed_documents(self, texts):
                raise NotImplementedError

            def embed_query(self, text):
                raise NotImplementedError

        setattr(documents_module, "Document", Document)
        setattr(embeddings_module, "Embeddings", Embeddings)


def _install_google_stubs() -> None:
    """Stub google.generativeai (Gemini SDK) for offline test runs."""
    try:
        import google.generativeai  # type: ignore  # noqa: F401
    except ModuleNotFoundError:
        _ensure_module("google")
        genai_module = _ensure_module("google.generativeai")
        genai_module.__spec__ = ModuleSpec("google.generativeai", loader=None)
        # google.generativeai.types sub-module (imported by llm_adapters.py)
        types_module = _ensure_module("google.generativeai.types")
        types_module.__spec__ = ModuleSpec("google.generativeai.types", loader=None)
        setattr(types_module, "GenerationConfig", type("GenerationConfig", (), {}))
        setattr(types_module, "HarmCategory", type("HarmCategory", (), {}))
        setattr(genai_module, "types", types_module)

        class _GenerativeModel:
            def __init__(self, *args: object, **kwargs: object) -> None:
                self.args = args
                self.kwargs = kwargs

            def generate_content(self, *_args, **_kwargs):
                return type("Response", (), {"text": lambda self: ""})()

        setattr(genai_module, "GenerativeModel", _GenerativeModel)
        setattr(genai_module, "GenerationConfig", types_module.GenerationConfig)
        setattr(genai_module, "configure", lambda *_a, **_k: None)


def _install_pydantic_stubs() -> None:
    """Stub pydantic for offline test runs (used by prompt_types.py and schemas.py)."""
    try:
        import pydantic  # type: ignore  # noqa: F401
    except ModuleNotFoundError:
        pydantic_module = _ensure_module("pydantic")
        pydantic_module.__spec__ = ModuleSpec("pydantic", loader=None)

        class _BaseModel:
            def __init__(self, **kwargs: object) -> None:
                for k, v in kwargs.items():
                    setattr(self, k, v)

            def model_dump(self) -> dict:
                return {k: v for k, v in self.__dict__.items() if not k.startswith("_")}

            def dict(self) -> dict:
                return self.model_dump()

            @classmethod
            def model_validate(cls, _obj):
                return cls()

        setattr(pydantic_module, "BaseModel", _BaseModel)
        setattr(pydantic_module, "Field", lambda *_a, **_k: None)


def _install_nltk_stubs() -> None:
    """Stub nltk for offline test runs (used by vectorstore_utils.py)."""
    try:
        import nltk  # type: ignore  # noqa: F401
    except ModuleNotFoundError:
        nltk_module = _ensure_module("nltk")
        nltk_module.__spec__ = ModuleSpec("nltk", loader=None)

        setattr(nltk_module, "data", type("data", (), {}))
        setattr(nltk_module, "download", lambda *_a, **_k: True)
        setattr(nltk_module, "sent_tokenize", lambda text: [text])
        setattr(nltk_module, "word_tokenize", lambda text: text.split())


def _install_chromadb_stubs() -> None:
    """Stub chromadb for offline test runs (used by vectorstore_utils.py)."""
    try:
        import chromadb  # type: ignore  # noqa: F401
    except ModuleNotFoundError:
        _ensure_module("chromadb")
        chromadb_module = sys.modules["chromadb"]
        chromadb_module.__spec__ = ModuleSpec("chromadb", loader=None)

        class _FakeCollection:
            def __init__(self, *args: object, **kwargs: object) -> None:
                pass

            def add(self, *_a, **_k) -> None:
                pass

            def query(self, *_a, **_k) -> dict:
                return {"documents": [[]], "metadatas": [[]], "distances": [[]]}

            def get(self, *_a, **_k) -> dict:
                return {"documents": [], "metadatas": []}

            def update(self, *_a, **_k) -> None:
                pass

            def delete(self, *_a, **_k) -> None:
                pass

        setattr(chromadb_module, "Collection", _FakeCollection)

        class _FakeClient:
            def __init__(self, *args: object, **kwargs: object) -> None:
                pass

            def create_collection(self, *_a, **_k):
                return _FakeCollection()

            def get_or_create_collection(self, *_a, **_k):
                return _FakeCollection()

            def delete_collection(self, *_a, **_k) -> None:
                pass

        setattr(chromadb_module, "Client", _FakeClient)
        setattr(chromadb_module, "PersistentClient", _FakeClient)


def _install_tkinter_stubs() -> None:
    if importlib.util.find_spec("tkinter") is not None:
        return

    tkinter_module = _ensure_module("tkinter")
    filedialog_module = _ensure_module("tkinter.filedialog")
    messagebox_module = _ensure_module("tkinter.messagebox")
    customtkinter_module = _ensure_module("customtkinter")

    class _DummyWidget:
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.args: tuple[object, ...] = args
            self.kwargs: dict[str, object] = dict(kwargs)

        def __call__(self, *args: object, **kwargs: object) -> None:
            return None

        def __getattr__(self, _name: str):
            return self._noop

        def _noop(self, *args: object, **kwargs: object) -> None:
            return None

    class _DummyVariable:
        def __init__(self, value: object | None = None, *args: object, **kwargs: object) -> None:
            self._value: object | None = value

        def get(self) -> object | None:
            return self._value

        def set(self, value: object) -> None:
            self._value = value

    class _DummyTclError(Exception):
        pass

    def _return_empty_string(*_args, **_kwargs) -> str:
        return ""

    def _return_false(*_args, **_kwargs) -> bool:
        return False

    def _return_none(*_args, **_kwargs) -> None:
        return None

    setattr(filedialog_module, "askdirectory", _return_empty_string)
    setattr(filedialog_module, "askopenfilename", _return_empty_string)
    setattr(filedialog_module, "asksaveasfilename", _return_empty_string)

    setattr(messagebox_module, "askyesno", _return_false)
    setattr(messagebox_module, "showinfo", _return_none)
    setattr(messagebox_module, "showwarning", _return_none)
    setattr(messagebox_module, "showerror", _return_none)

    setattr(tkinter_module, "filedialog", filedialog_module)
    setattr(tkinter_module, "messagebox", messagebox_module)
    setattr(tkinter_module, "Tk", _DummyWidget)
    setattr(tkinter_module, "Toplevel", _DummyWidget)
    setattr(tkinter_module, "Text", _DummyWidget)
    setattr(tkinter_module, "TclError", _DummyTclError)
    setattr(tkinter_module, "END", "end")
    setattr(tkinter_module, "INSERT", "insert")
    setattr(tkinter_module, "BOTH", "both")

    tkinter_module.__spec__ = ModuleSpec("tkinter", loader=None)
    filedialog_module.__spec__ = ModuleSpec("tkinter.filedialog", loader=None)
    messagebox_module.__spec__ = ModuleSpec("tkinter.messagebox", loader=None)
    customtkinter_module.__spec__ = ModuleSpec("customtkinter", loader=None)

    setattr(customtkinter_module, "CTkToplevel", _DummyWidget)
    setattr(customtkinter_module, "CTkTextbox", _DummyWidget)
    setattr(customtkinter_module, "CTkLabel", _DummyWidget)
    setattr(customtkinter_module, "CTkFrame", _DummyWidget)
    setattr(customtkinter_module, "CTkButton", _DummyWidget)
    setattr(customtkinter_module, "CTkEntry", _DummyWidget)
    setattr(customtkinter_module, "CTkCheckBox", _DummyWidget)
    setattr(customtkinter_module, "BooleanVar", _DummyVariable)


_install_openai_stubs()
_install_langchain_openai_stubs()
_install_azure_stubs()
_install_langchain_core_stubs()
_install_google_stubs()
_install_pydantic_stubs()
_install_nltk_stubs()
_install_chromadb_stubs()
_install_tkinter_stubs()
