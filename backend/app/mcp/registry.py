"""MCP connector registry and approval-gated workflow actions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID

from app.config import Settings
from app.logging import logger


class MCPConnector(ABC):
    name: str

    @abstractmethod
    async def execute(self, action_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def is_enabled(self, settings: Settings) -> bool:
        raise NotImplementedError


class EmailConnector(MCPConnector):
    name = "email"

    def is_enabled(self, settings: Settings) -> bool:
        return settings.mcp_connectors_enabled and settings.mcp_email_enabled

    async def execute(self, action_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        if action_type == "send_application":
            return {
                "status": "queued",
                "message": f"Draft email to {payload.get('to')} prepared (MCP email stub).",
                "subject": payload.get("subject", "Job Application"),
            }
        if action_type == "draft_follow_up":
            return {"status": "drafted", "body_preview": payload.get("body", "")[:200]}
        raise ValueError(f"Unsupported email action: {action_type}")


class CalendarConnector(MCPConnector):
    name = "calendar"

    def is_enabled(self, settings: Settings) -> bool:
        return settings.mcp_connectors_enabled and settings.mcp_calendar_enabled

    async def execute(self, action_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        if action_type == "schedule_interview_prep":
            return {
                "status": "scheduled",
                "event_title": payload.get("title", "Interview Prep"),
                "start": payload.get("start"),
                "end": payload.get("end"),
            }
        if action_type == "block_application_time":
            return {"status": "blocked", "duration_minutes": payload.get("duration_minutes", 60)}
        raise ValueError(f"Unsupported calendar action: {action_type}")


class JobPortalConnector(MCPConnector):
    name = "job_portals"

    def is_enabled(self, settings: Settings) -> bool:
        return settings.mcp_connectors_enabled and settings.mcp_job_portals_enabled

    async def execute(self, action_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        if action_type == "submit_application":
            return {
                "status": "submitted_stub",
                "portal": payload.get("portal", "generic"),
                "job_url": payload.get("job_url"),
                "tracking_id": payload.get("tracking_id", "stub-001"),
            }
        if action_type == "fetch_job_posting":
            return {
                "status": "fetched_stub",
                "title": payload.get("title", "Unknown Role"),
                "description": payload.get("description", ""),
            }
        raise ValueError(f"Unsupported job portal action: {action_type}")


class MCPRegistry:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._connectors: dict[str, MCPConnector] = {
            EmailConnector.name: EmailConnector(),
            CalendarConnector.name: CalendarConnector(),
            JobPortalConnector.name: JobPortalConnector(),
        }

    def list_connectors(self) -> list[dict[str, Any]]:
        return [
            {
                "name": name,
                "enabled": connector.is_enabled(self.settings),
                "actions": _actions_for(name),
            }
            for name, connector in self._connectors.items()
        ]

    async def dispatch(
        self,
        connector_name: str,
        action_type: str,
        payload: dict[str, Any],
        approved: bool,
    ) -> dict[str, Any]:
        connector = self._connectors.get(connector_name)
        if not connector:
            raise ValueError(f"Unknown connector: {connector_name}")
        if not connector.is_enabled(self.settings):
            raise PermissionError(
                f"Connector '{connector_name}' is disabled. Enable MCP_CONNECTORS_ENABLED and the connector flag."
            )
        if not approved:
            return {
                "status": "pending_approval",
                "connector": connector_name,
                "action_type": action_type,
                "payload": payload,
                "message": "User approval required before executing external workflow action.",
            }

        logger.info("mcp_execute", connector=connector_name, action=action_type)
        return await connector.execute(action_type, payload)


def _actions_for(connector_name: str) -> list[str]:
    mapping = {
        "email": ["send_application", "draft_follow_up"],
        "calendar": ["schedule_interview_prep", "block_application_time"],
        "job_portals": ["submit_application", "fetch_job_posting"],
    }
    return mapping.get(connector_name, [])
