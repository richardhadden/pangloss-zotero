import re

from pangloss.exceptions import PanglossConfigError
from pangloss.models import BaseMeta, BaseNode, HeritableTrait, ReferenceViewBase
from pangloss.neo4j.create import (
    Identifier,
    QueryObject,
    get_properties_as_writeable_dict,
)
from pangloss.neo4j.database import DatabaseUtils
from pydantic import AnyHttpUrl
from ulid import ULID

from pangloss_zotero.zotero_types import ZoteroItemResponse


class ReferenceType(HeritableTrait):
    pass


class ZoteroEntry(BaseNode, ReferenceType):
    class Meta(BaseMeta):
        create = False
        edit = False
        label_field = "citation"

    zotero_key: str
    zotero_group_id: int
    zotero_group_name: str
    zotero_version: int
    zotero_url: AnyHttpUrl
    csljson: str
    bib: str
    citation: str

    class Reference(ReferenceViewBase):
        citation: str

    def __init_subclass__(cls):
        raise PanglossConfigError("ZoteroEntry cannot be subclassed")

    @staticmethod
    def from_zotero_item_response(item: ZoteroItemResponse):
        label = re.sub("<[^<]+?>", "", (item["citation"]))

        return __class__(
            label=label,
            type="ZoteroEntry",
            zotero_key=item["key"],
            zotero_group_id=item["library"]["id"],
            zotero_group_name=item["library"]["name"],
            zotero_version=item["version"],
            zotero_url=item["links"]["self"]["href"],
            csljson=str(item["csljson"]),
            bib=item["bib"],
            citation=item["citation"],
            created_when=item["data"]["dateAdded"],
            created_by=item["meta"]["createdByUser"]["username"],
            modified_when=item["data"]["dateModified"],
            modified_by="",
        )

    async def _create_method(
        self,
        current_username: str | None = None,
        use_deferred_query: bool = False,
        return_edit_view: bool = False,
    ):
        query_object = QueryObject()
        query_object.return_identifier = Identifier()

        params_dict = {
            **get_properties_as_writeable_dict(self),
            "is_deleted": False,
            "label": self.label,
        }

        zotero_key_identifier = query_object.params.add(self.zotero_key)

        create_node_data_identifier = query_object.params.add(
            {"id": str(ULID()), **params_dict}
        )
        update_node_data_identifier = query_object.params.add(params_dict)

        query_object.merge_query_strings.append(f"""
        MERGE ({query_object.return_identifier}:ZoteroEntry:BaseNode:PgIndexableNode:ReferenceType {{zotero_key: ${zotero_key_identifier}}})
            ON CREATE
                SET {query_object.return_identifier} += ${create_node_data_identifier}
            ON MATCH
                SET {query_object.return_identifier} += ${update_node_data_identifier}
        """)

        saved_item = await DatabaseUtils._cypher_write(
            query=query_object.to_query_string(), params=query_object.params
        )
        return saved_item
