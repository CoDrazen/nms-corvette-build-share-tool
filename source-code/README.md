# Upstream Source Snapshots

The accompanying archives provide source snapshots corresponding to the
bundled libNOM components:

| Archive | Component | Upstream revision |
| --- | --- | --- |
| `libNOM.io-cli-652aabb-source.tar.gz` | Windows CLI | [652aabb0147888776a088909cdb13bccbd3d9588](https://github.com/zencq/libNOM.io/tree/652aabb0147888776a088909cdb13bccbd3d9588) |
| `libNOM.io-0.14.2-45c290b-source.tar.gz` | Linux CLI and Microsoft helper dependency | [45c290becc38b9ef4c49e5528e5f67905ff616d9](https://github.com/zencq/libNOM.io/tree/45c290becc38b9ef4c49e5528e5f67905ff616d9) |
| `libNOM.map-0.13.8-99a7d65.tar.gz` | libNOM.map 0.13.8 | [99a7d65d69fc563fb3b0ce64f5fb8e1961f0a42c](https://github.com/zencq/libNOM.map/tree/99a7d65d69fc563fb3b0ce64f5fb8e1961f0a42c) |

The libNOM.io snapshots omit the large binary test ZIP files under
`libNOM.test/Resources/`; all other files from the upstream snapshots are
included. The complete upstream archives, including those binary fixtures,
are available at the revision links above and from:

- https://github.com/zencq/libNOM.io/archive/652aabb0147888776a088909cdb13bccbd3d9588.tar.gz
- https://github.com/zencq/libNOM.io/archive/45c290becc38b9ef4c49e5528e5f67905ff616d9.tar.gz

The libNOM.map archive is an unmodified upstream source archive. The Microsoft
helper source and build script are supplied separately in `../microsoft_helper/`.
See `../THIRD_PARTY_NOTICES.md` for the associated licenses and notices.
