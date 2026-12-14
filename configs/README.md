# Local MCP server profiles

The operator creates a local JSON catalog outside Git and sets MCP_SENTINEL_SERVER_PROFILES to its path before starting the backend. No profile is registered by default. Each key maps to an absolute executable path (the trusted Python interpreter) and absolute .py script path. The administrative API accepts only a catalog key, not an executable, argument, environment, URL or arbitrary command. See server_profiles.example.json for the shape. Example paths are placeholders and must be replaced locally.

The executable and script are trusted operator assets, not untrusted input. Restrict the catalog and executable/script files using OS permissions; never load profiles from user-uploaded content. The child process is not an OS sandbox and inherits SDK-selected environment variables. The operator must review the code and dependencies and use a restricted local account. Restart the backend after changing the catalog. Do not expose the local backend remotely.
