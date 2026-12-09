"""Authentication, token refresh, and device registration helpers."""

from eduvulcan.auth.ap import (
    decode_jwt_payload,
    get_tenant_from_token,
    is_jwt_expired,
    parse_ap_input,
    refresh_ap_if_needed,
)
from eduvulcan.auth.register import register_hebe_students, register_jwt_for_all_tenants
from eduvulcan.auth.routing import fetch_routing_rules, resolve_tenant_host

__all__ = [
    "decode_jwt_payload",
    "fetch_routing_rules",
    "get_tenant_from_token",
    "is_jwt_expired",
    "parse_ap_input",
    "refresh_ap_if_needed",
    "register_hebe_students",
    "register_jwt_for_all_tenants",
    "resolve_tenant_host",
]
