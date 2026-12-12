"""Registry of ModelAdapter implementations, selected by name via TADBIR_AI_ADAPTER."""

from collections.abc import Callable

from app.ai.adapter import ModelAdapter
from app.ai.baseline import BaselineAdapter

AdapterFactory = Callable[[bool], ModelAdapter]


def _baseline(available: bool) -> ModelAdapter:
    return BaselineAdapter(available=available)


def _friend_model(available: bool) -> ModelAdapter:
    # Imported lazily so heavy ML dependencies are only needed when this adapter is selected.
    from app.ai.friend_model import FriendModelAdapter

    return FriendModelAdapter(available=available)


_REGISTRY: dict[str, AdapterFactory] = {
    "baseline": _baseline,
    "friend_model": _friend_model,
}


def register_adapter(name: str, factory: AdapterFactory) -> None:
    """Register an adapter factory under a name (useful for tests and plugins)."""
    _REGISTRY[name] = factory


def build_adapter(name: str, *, available: bool) -> ModelAdapter:
    """Build the adapter registered under `name`; fail loudly on an unknown name."""
    try:
        factory = _REGISTRY[name]
    except KeyError:
        known = ", ".join(sorted(_REGISTRY))
        raise ValueError(f"Unknown AI adapter '{name}'. Registered adapters: {known}") from None
    return factory(available)
