from __future__ import annotations

import pytest

from rai.ground_transform_receipt import (
    AffineTransformLaw,
    build_affine_ground_transform_receipt,
    iterate_law,
    navigate_ground_transform,
    power_affine_law,
    verify_ground_transform_receipt,
)


def test_affine_receipt_navigates_large_timestamp_without_enumerating() -> None:
    # Math: f(x)=5x+11 mod 2^32 is an affine endomorphism of Z/(2^32)Z.
    law = AffineTransformLaw(multiplier=5, increment=11, modulus=2**32)

    # Math: the confirmed ground is x_g=f^g(x_0); after confirmation, every
    # target coordinate is addressed by x_t=f^(t-g)(x_g).
    receipt = build_affine_ground_transform_receipt(
        initial_state=3,
        law=law,
        ground_timestamp=32,
        operation_id="test.affine.32bit",
    )

    verification = verify_ground_transform_receipt(receipt)
    assert verification["verified"] is True
    assert receipt["coordinate_domain"] == "Z"
    assert receipt["procedural_memory"]["stored_as"] == "ground + operation + navigation law, not enumerated states"

    target = 10**12 + 123
    read = navigate_ground_transform(receipt, target_coordinate=target)

    # Math: f^(t-g) o f^g = f^t, so a single ground receipt can certify a
    # trillion-step coordinate using logarithmic composition metadata.
    assert read["proof"]["proven"] is True
    assert read["target_coordinate"] == target
    assert read["delta_power"]["navigation_steps"] < 100
    expected = power_affine_law(law, target).law.apply(3)
    assert read["result_state"] == expected


def test_affine_receipt_matches_direct_iteration_on_small_window() -> None:
    # Math: bounded direct iteration is the falsification gate for the receipt
    # theorem before using the logarithmic law at larger coordinates.
    law = AffineTransformLaw(multiplier=13, increment=7, modulus=257)
    receipt = build_affine_ground_transform_receipt(
        initial_state=44,
        law=law,
        ground_timestamp=9,
        operation_id="test.affine.small-prime-ring",
    )

    for target in range(9, 48):
        read = navigate_ground_transform(receipt, target_coordinate=target)
        assert read["proof"]["proven"] is True
        assert read["result_state"] == iterate_law(law, 44, target)


def test_invertible_affine_receipt_can_read_before_ground() -> None:
    # Math: because gcd(7,2^16)=1, f has an inverse on Z/(2^16)Z and the
    # receipt coordinate domain extends from forward time N to all integer time Z.
    law = AffineTransformLaw(multiplier=7, increment=19, modulus=2**16)
    receipt = build_affine_ground_transform_receipt(
        initial_state=1234,
        law=law,
        ground_timestamp=40,
        operation_id="test.affine.backward",
    )

    read = navigate_ground_transform(receipt, target_coordinate=5)

    assert receipt["inverse_available"] is True
    assert read["delta_from_ground"] == -35
    assert read["proof"]["proven"] is True
    assert read["result_state"] == iterate_law(law, 1234, 5)


def test_noninvertible_affine_receipt_rejects_before_ground_read() -> None:
    # Math: gcd(2,16)!=1, so f(x)=2x+1 mod 16 is not bijective; no inverse
    # bridge law exists for coordinates before the confirmed ground.
    law = AffineTransformLaw(multiplier=2, increment=1, modulus=16)
    receipt = build_affine_ground_transform_receipt(
        initial_state=1,
        law=law,
        ground_timestamp=6,
        operation_id="test.affine.no-inverse",
    )

    assert receipt["inverse_available"] is False
    assert receipt["coordinate_domain"] == "N>=ground_timestamp"
    with pytest.raises(ValueError, match="requires invertible operation"):
        navigate_ground_transform(receipt, target_coordinate=3)
