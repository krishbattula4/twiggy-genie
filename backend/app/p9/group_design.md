# Historical P9 design draft

Superseded by [the integrated contract](../../../docs/p9-integration.md). The implementation uses one serialized PostgreSQL aggregate and existing commerce checkout tables, not the originally proposed six-table schema. Pure group_policy helpers remain reference/test utilities; live confirmation uses the shared checkout service and authenticated owner action capabilities.
