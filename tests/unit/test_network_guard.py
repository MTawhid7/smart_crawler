import pytest

from smart_crawler.policy.network import (
    UnsafeTarget,
    check_peer,
    is_public_address,
    resolve_public,
)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "::1",
        "fe80::1",
        "fc00::1",
        "::ffff:127.0.0.1",
        "224.0.0.1",
    ],
)
def test_non_public_addresses(address: str) -> None:
    assert is_public_address(address) is False


@pytest.mark.parametrize("address", ["93.184.215.14", "2606:4700:4700::1111"])
def test_public_addresses(address: str) -> None:
    assert is_public_address(address) is True


async def test_mixed_resolution_is_unsafe() -> None:
    async def resolver(host: str, port: int) -> list[str]:
        return ["93.184.215.14", "10.0.0.1"]

    with pytest.raises(UnsafeTarget, match=r"10\.0\.0\.1"):
        await resolve_public("site.test", 443, resolver)


async def test_ip_literal_skips_resolver() -> None:
    async def resolver(host: str, port: int) -> list[str]:
        raise AssertionError("resolver must not be called for IP literals")

    with pytest.raises(UnsafeTarget):
        await resolve_public("127.0.0.1", 80, resolver)
    with pytest.raises(UnsafeTarget):
        await resolve_public("::1", 80, resolver)


async def test_empty_resolution_is_unsafe() -> None:
    async def resolver(host: str, port: int) -> list[str]:
        return []

    with pytest.raises(UnsafeTarget):
        await resolve_public("site.test", 443, resolver)


def test_check_peer() -> None:
    with pytest.raises(UnsafeTarget, match="peer address unavailable"):
        check_peer(None)
    with pytest.raises(UnsafeTarget):
        check_peer(("10.0.0.1", 443))
    assert check_peer(("93.184.215.14", 443)) is None
    assert check_peer(("2606:4700:4700::1111", 443, 0, 0)) is None
