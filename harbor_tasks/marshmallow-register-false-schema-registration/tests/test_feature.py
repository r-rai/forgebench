import pytest
from marshmallow import Schema, fields
from marshmallow.class_registry import get_class
from marshmallow.exceptions import RegistryError


def test_schema_with_register_false_is_not_added_to_class_registry():
    class RegistryIsolationCustomerSchema(Schema):
        class Meta:
            register = False

        email = fields.Email()

    with pytest.raises(RegistryError):
        get_class("RegistryIsolationCustomerSchema")


def test_schema_from_dict_is_not_added_to_class_registry():
    generated_schema = Schema.from_dict(
        {"order_id": fields.Int()},
        name="RegistryIsolationGeneratedOrderSchema",
    )

    assert generated_schema.__name__ == "RegistryIsolationGeneratedOrderSchema"

    with pytest.raises(RegistryError):
        get_class("RegistryIsolationGeneratedOrderSchema")
