"""Fetch the CC0 Wikidata sitelink for Earth three times on one runtime."""

from __future__ import annotations

import asyncio

from loguru import logger

from uncertainAPI.core import (
    ContractSpec,
    IntegrationPlan,
    IntegrationSpec,
    MappingSpec,
    SourceSpec,
)
from uncertainAPI.log import setup_logger
from uncertainAPI.runtime import (
    SqliteCheckpointStore,
    SqliteRecordStore,
    create_standard_runtime,
)

plan = IntegrationPlan(
    integration_id="wikidata-earth-sitelink",
    plan_version="1",
    integration=IntegrationSpec(
        source=SourceSpec(
            type="http_json",
            endpoint=(
                "https://www.wikidata.org/w/rest.php/wikibase/v1/"
                "entities/items/Q2/sitelinks/enwiki"
            ),
            headers={
                "User-Agent": "uncertainAPI/0.2 (https://uncertainapi.com)",
                "Accept": "application/json",
            },
        ),
        mapping=MappingSpec(
            fields={
                "title": "title",
                "badge": "badges[0]",
                "article_url": "url",
            },
        ),
        contract=ContractSpec(
            name="EarthSitelink",
            version="1",
            schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "badge": {"type": "string"},
                    "article_url": {"type": "string"},
                },
                "required": ["title", "badge", "article_url"],
                "additionalProperties": False,
            },
        ),
    ),
)


async def main() -> None:
    setup_logger("INFO")
    database = "checkpoints.sqlite"
    runtime = create_standard_runtime(
        checkpoint_store=SqliteCheckpointStore(database),
        record_store=SqliteRecordStore(database),
    )
    for number in (1, 2, 3):
        result = await runtime.execute(plan, execution_id=f"run-{number}")
        logger.info(f"run {number}")
        for record in result.records:
            logger.info(f"{record}")


if __name__ == "__main__":
    asyncio.run(main())
