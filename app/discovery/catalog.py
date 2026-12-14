"""Paginated, all-or-nothing discovery over an initialized SDK session."""

from app.authentication.errors import AuthError
from app.discovery.definitions import InspectedDefinition, inspect_definition

MAX_PAGES = 16
MAX_TOOLS = 256
MAX_CATALOG_BYTES = 2 * 1024 * 1024


async def read_catalog(session) -> list[InspectedDefinition]:
    seen = set()
    cursors = set()
    items = []
    total_bytes = 0
    cursor = None
    for _ in range(MAX_PAGES):
        page = await session.list_tools(cursor=cursor)
        for tool in page.tools:
            document = tool.model_dump(mode="json", by_alias=True, exclude_none=True)
            item = inspect_definition(document)
            if item.name in seen:
                raise AuthError(422, "DUPLICATE_TOOL_NAME")
            seen.add(item.name)
            total_bytes += len(item.canonical.encode("utf-8"))
            items.append(item)
            if len(items) > MAX_TOOLS or total_bytes > MAX_CATALOG_BYTES:
                raise AuthError(422, "CATALOG_LIMIT_EXCEEDED")
        cursor = page.nextCursor
        if cursor is None:
            return items
        if not isinstance(cursor, str) or not cursor or len(cursor) > 2048 or cursor in cursors:
            raise AuthError(422, "CATALOG_CURSOR_INVALID")
        cursors.add(cursor)
    raise AuthError(422, "CATALOG_PAGE_LIMIT")
