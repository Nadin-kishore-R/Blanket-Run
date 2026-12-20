"""Abstract store interface implemented by LocalStore and DynamoStore."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

CLAIM_CONDITION_EXPR = "#status = :available"
RELEASE_CONDITION_EXPR = "#status = :claimed AND claimed_by = :vid"
REDIRECT_CONDITION_EXPR = "#status = :claimed AND claimed_by = :vid"
SWEEP_CONDITION_EXPR = "#status = :claimed AND claim_expires_at < :now"
DELIVER_SHELTER_CONDITION_EXPR = "remaining_needed >= :q"
DELIVER_BUNDLE_CONDITION_EXPR = (
    "#status = :claimed AND claimed_by = :vid "
    "AND quantity_remaining = :expected AND claim_expires_at >= :now"
)
SHELTER_PATCH_CONDITION_EXPR = "remaining_needed >= :zero"


class BlanketStore(ABC):
    mode: str = "local"

    @abstractmethod
    def seed(self, bundles: list[dict[str, Any]], shelters: list[dict[str, Any]], reset: bool = True) -> None:
        """Seed or reset bundles and shelters."""

    @abstractmethod
    def list_bundles(self, status: str | None = None, item_type: str | None = None) -> list[dict[str, Any]]:
        """List donation bundles."""

    @abstractmethod
    def get_bundle(self, bundle_id: str, consistent: bool = True) -> dict[str, Any] | None:
        """Fetch a single bundle."""

    @abstractmethod
    def list_shelters(self) -> list[dict[str, Any]]:
        """List shelters."""

    @abstractmethod
    def get_shelter(self, shelter_id: str, consistent: bool = True) -> dict[str, Any] | None:
        """Fetch a single shelter."""

    @abstractmethod
    def claim_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        shelter_id: str,
        urgency_at_claim: str,
        claim_ttl_seconds: int,
        request_id: str,
    ) -> dict[str, Any]:
        """Conditionally claim a bundle. Raises ConflictError on race loss."""

    @abstractmethod
    def release_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        request_id: str,
    ) -> dict[str, Any]:
        """Conditionally release a claimed bundle (owner only)."""

    @abstractmethod
    def redirect_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        new_shelter_id: str,
        new_urgency: str,
        request_id: str,
    ) -> dict[str, Any]:
        """Conditionally redirect an active claim to another shelter."""

    @abstractmethod
    def deliver_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        request_id: str,
    ) -> dict[str, Any]:
        """Atomically deliver min(bundle.remaining, shelter.remaining)."""

    @abstractmethod
    def sweep_expired_claims(self, request_id: str = "sweep") -> list[dict[str, Any]]:
        """Auto-release claims where claim_expires_at < now."""

    @abstractmethod
    def patch_shelter(
        self,
        shelter_id: str,
        updates: dict[str, Any],
        actor: str,
        request_id: str,
    ) -> dict[str, Any]:
        """Conditionally update shelter remaining_needed, urgency, or temp_c."""

    @abstractmethod
    def log_activity(self, entry: dict[str, Any]) -> dict[str, Any]:
        """Append an activity log item."""

    @abstractmethod
    def list_activity(self, limit: int = 50) -> list[dict[str, Any]]:
        """List recent activity log items newest first."""

    @abstractmethod
    def get_idempotency(self, key: str) -> dict[str, Any] | None:
        """Return stored idempotency response if already completed."""

    @abstractmethod
    def reserve_idempotency(self, key: str) -> bool:
        """Reserve an idempotency key atomically. Returns True if newly reserved."""

    @abstractmethod
    def save_idempotency(self, key: str, status_code: int, body: dict[str, Any]) -> None:
        """Store the response body for an idempotency key."""
