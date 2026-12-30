"""Small, side-effect-free rules used by the Review presentation."""


def should_draw_best_move_arrow(record, played_move, decision_board):
    """Hide a conflicting arrow when the played move is itself labelled Best.

    A Review label of ``Best`` can mean the played move is score-equivalent to
    the engine's top MultiPV move.  In that case, showing a second green arrow
    misleadingly suggests that the played move was inferior.
    """
    if not record or decision_board is None:
        return False
    best_move = record.get("best_move")
    if best_move not in decision_board.legal_moves:
        return False
    if best_move == played_move:
        return True
    return record.get("cat") != "Best"
