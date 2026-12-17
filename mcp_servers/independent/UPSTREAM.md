# Independent MCP Tool Server snapshot

Source: kamal2025ppp-ctrl/MCP-Tool-Server
Revision: 52411597d0a28f28f578d72ca545174bd769138c

The five source files are bundled so the private sibling repository need not be
cloned in Codespaces. The entry point explicitly adds its trusted directory to
support Python -I. The tool implementations and SQLite store are otherwise
unchanged. The two repositories remain independently editable; updates to the
upstream source are not automatically synchronized.

The local database is created under this directory's data/ on first connection.
It is ignored by Git and contains synthetic records only.
