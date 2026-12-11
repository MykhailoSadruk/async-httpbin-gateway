from app.operations.base import Operation

operations: list[Operation] = []


def operation[T: Operation](cls: type[T]) -> type[T]:
    operations.append(cls())
    return cls
