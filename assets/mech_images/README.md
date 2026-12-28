# Optional mech image pack source

Place only images that are cleared for redistribution in this folder, then list each one in
`manifest.json`.

Manifest format:

```json
{
  "format_version": 1,
  "images": [
    { "unit_id": "atlas-as7-d", "file": "atlas-as7-d.webp" }
  ]
}
```

- `unit_id` must exactly match the existing local catalogue unit ID.
- Each file must be in this folder and use WebP, PNG, or JPEG.
- Do not add Master Unit List or other third-party artwork unless its licence or written
  permission allows redistribution in a downloadable pack.

The tagged-release workflow creates a separate `Mech-Images-Pack.zip` only when the
manifest lists one or more images. The main program release is built independently.
