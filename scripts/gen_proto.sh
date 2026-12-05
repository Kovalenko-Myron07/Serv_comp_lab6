#!/bin/sh
# Generate Python gRPC stubs from proto/auth.proto.
# Usage: scripts/gen_proto.sh [output_dir ...]
# Without arguments the stubs are generated into services/*/generated/.
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)

if [ "$#" -eq 0 ]; then
    set -- "$ROOT/services/user_service/generated" "$ROOT/services/expense_service/generated"
fi

for OUT in "$@"; do
    mkdir -p "$OUT"
    python -m grpc_tools.protoc \
        -I "$ROOT/proto" \
        --python_out="$OUT" \
        --grpc_python_out="$OUT" \
        --pyi_out="$OUT" \
        "$ROOT/proto/auth.proto"
    echo "gRPC stubs generated in $OUT"
done
