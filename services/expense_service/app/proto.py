"""Access to the gRPC stubs generated from proto/auth.proto.

The stubs are generated into <service>/generated (see scripts/gen_proto.sh,
in Docker this happens during the image build) and are not stored in Git.
"""

import os
import sys

GENERATED_DIR = os.getenv("PROTO_GENERATED_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generated"
)
if GENERATED_DIR not in sys.path:
    sys.path.insert(0, GENERATED_DIR)

import auth_pb2  # noqa: E402
import auth_pb2_grpc  # noqa: E402

__all__ = ["auth_pb2", "auth_pb2_grpc"]
