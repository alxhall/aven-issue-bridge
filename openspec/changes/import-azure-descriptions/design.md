# Design

Request `System.Description` in the same bounded batch as the existing metadata. Azure omits an unset field; treat missing, null, and visually empty markup as no description. Reject unexpected types rather than writing partial results. A profile can set `metadata_only = true` to omit the field from the request.

Use the standard-library HTML parser to extract text, preserving paragraph, line, and list breaks and decoding HTML entities. Ignore script, style, embedded-resource markup, and attributes; do not make requests based on description content. Store the result as plain text, not raw HTML.

Pass the description into the existing pull planner. That path previews fills without printing the body, handles duplicate/deleted matches, and uses the existing hash guard for empty Aven descriptions. No additional write path or dependency is needed. The direct-URL follow-up will reuse this conversion.
