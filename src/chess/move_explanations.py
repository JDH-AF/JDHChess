"""Tactical and positional explanations for JDH Chess Game Review.

This module intentionally does not run an engine. It translates the engine's
principal variations and score changes into short, concrete, conservative
comments. Tactical claims are made only when the motif appears in a legal PV.
"""
from __future__ import annotations

import chess

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}
PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}


def _piece_name(piece_type: int) -> str:
    return PIECE_NAMES.get(piece_type, "piece")


# These are strategic summaries, not forced move prescriptions.  They give the
# player the purpose of the opening structure after the ECO name is recognised.
_OPENING_PLANS = {
    "sicilian defense": (
        "Black contests the centre from the flank and accepts an asymmetrical pawn structure; "
        "White usually builds central space while Black looks for counterplay on the c-file and queenside."
    ),
    "french defense": (
        "Black challenges White's centre with ...d5 and often prepares ...c5; "
        "White has space, while Black relies on a solid pawn chain and counterattacks its base."
    ),
    "caro-kann defense": (
        "Black supports ...d5 with ...c6, aiming for a sound structure and a freer light-squared bishop; "
        "White usually tries to use the space advantage before Black finishes development."
    ),
    "scandinavian defense": (
        "Black challenges e4 immediately with ...d5; the key is to develop the queen without losing tempi "
        "while White uses the lead in development and central space."
    ),
    "alekhine defense": (
        "Black invites White to advance the e-pawn and build a large centre, then plans to undermine it "
        "with piece pressure and pawn breaks such as ...d6."
    ),
    "pirc defense": (
        "Black allows White to occupy the centre and attacks it later with ...c5 or ...e5; "
        "White must turn the space advantage into activity before Black's counterplay arrives."
    ),
    "modern defense": (
        "Black develops the bishop on g7 and controls the centre from a distance; "
        "the typical counterplay comes from ...c5 or ...e5 once White's centre is defined."
    ),
    "open game": (
        "Both sides contest the centre with e-pawns; rapid piece development and king safety matter "
        "before either side commits to a pawn break."
    ),
    "ruy lopez": (
        "White pressures the c6-knight, indirectly increasing pressure on e5; "
        "Black must maintain the centre while both sides prepare a favourable central break."
    ),
    "italian game": (
        "White's bishop eyes f7 and supports a later d4 push; both sides develop quickly, "
        "and the central tension often decides whether the game stays manoeuvring or opens tactically."
    ),
    "two knights defense": (
        "Black develops actively with ...Nf6 and challenges e4; White can seek pressure on f7, "
        "so development and king safety are especially important."
    ),
    "scotch game": (
        "White opens the centre early with d4 to gain space and active piece play; "
        "Black should develop efficiently and avoid letting White keep an uncontested initiative."
    ),
    "petrov defense": (
        "Black mirrors White's development and immediately challenges e4; "
        "the struggle is often about central equality and avoiding passive piece placement."
    ),
    "philidor defense": (
        "Black supports the e5-pawn with ...d6, accepting a compact setup; "
        "White usually seeks more space and must avoid allowing Black an easy ...d5 break."
    ),
    "vienna game": (
        "White supports e4 with the knight and keeps the option of f4; "
        "Black should challenge the centre before White turns the extra space into an attack."
    ),
    "queen's gambit": (
        "White challenges d5 with c4 and aims for central and queenside pressure; "
        "Black must decide whether to hold the centre, exchange on c4, or support it with ...e6 or ...c6."
    ),
    "slav defense": (
        "Black supports d5 with ...c6 while keeping the c8-bishop relatively free; "
        "White seeks activity and central space without allowing Black an easy equalising break."
    ),
    "london system": (
        "White builds a compact d4-e3-c3 structure and develops the dark-squared bishop outside the pawn chain; "
        "the usual plans are e4, kingside activity, or pressure against the opponent's central pawns."
    ),
    "dutch defense": (
        "Black uses ...f5 to control e4 and create kingside ambitions, but the move also weakens the king; "
        "White can challenge the centre and target the dark squares."
    ),
    "king's indian defense": (
        "Black allows White a broad centre, then attacks it with ...e5 or ...c5; "
        "the plans are often a central struggle for White and kingside counterplay for Black."
    ),
    "grunfeld defense": (
        "Black allows a large White centre and attacks it with pieces and ...c5/...e5; "
        "White must use the space while keeping the centre adequately supported."
    ),
    "nimzo-indian defense": (
        "Black pins the c3-knight with ...Bb4 and fights for control of e4; "
        "White must decide between releasing the pin, accepting structural changes, or building a broad centre."
    ),
    "queen's indian defense": (
        "Black controls the long diagonal and the e4-square with a flexible queenside fianchetto; "
        "White usually tries to secure central space without allowing ...Bb4 or ...d5 to equalise comfortably."
    ),
    "catalan opening": (
        "White fianchettoes the bishop on g2 to pressure the long diagonal and the queenside; "
        "Black must decide how to handle the c4-pawn and whether to keep or release the central tension."
    ),
    "english opening": (
        "White controls d5 from the flank and keeps the centre flexible; "
        "the position can transpose into queen's-pawn or reversed Sicilian structures depending on the next breaks."
    ),
    "reti opening": (
        "White develops flexibly and pressures the centre from the flanks rather than occupying it immediately; "
        "the key is to choose the right moment for c4 or e4."
    ),
    "bird opening": (
        "White uses f4 to claim e5 and create kingside space, but must watch the weakened e1-h4 diagonal "
        "and avoid falling behind in development."
    ),
    "king's gambit": (
        "White offers the f-pawn to open lines and accelerate development; "
        "Black can accept material, but must be accurate while the king and f-file become vulnerable."
    ),
    "danish gambit": (
        "White offers central pawns for rapid development and open diagonals; "
        "Black's task is to consolidate the extra material without losing tempi to the active bishops."
    ),
    "budapest gambit": (
        "Black gives up a pawn for rapid piece activity and pressure on e5; "
        "White should consolidate carefully and avoid letting Black's pieces seize the initiative."
    ),
    "albin countergambit": (
        "Black sacrifices a pawn to gain space with ...d4 and active piece play; "
        "White should challenge the advanced pawn and avoid allowing Black a lasting bind."
    ),
    "benko gambit": (
        "Black gives a queenside pawn for open a- and b-files and long-term pressure; "
        "White's priority is to consolidate the extra pawn and reduce Black's piece activity."
    ),
}


def _opening_context_sentence(board_before, move, category):
    """Explain the named opening and its typical strategic plans when known."""
    if move not in board_before.legal_moves:
        return None
    try:
        from src.chess.opening_names import identify_opening_after_move
        opening = identify_opening_after_move(board_before, move)
    except (ImportError, AttributeError, TypeError, ValueError):
        opening = None
    if not opening:
        return None

    name = opening.get("name") or opening.get("family")
    family = str(opening.get("family") or name).strip().lower().replace("defence", "defense")
    plan = _OPENING_PLANS.get(family)
    if plan is None and not family.endswith((" defense", " opening", " game")):
        plan = _OPENING_PLANS.get(f"{family} defense") or _OPENING_PLANS.get(f"{family} opening")
    if plan is None and family.startswith("queen's gambit"):
        plan = _OPENING_PLANS.get("queen's gambit")
    if plan is None:
        plan = (
            "The strategic task is to complete development, keep the king safe, and prepare a pawn break "
            "that challenges the opponent's central control."
        )
    eco = f" (ECO {opening['eco']})" if opening.get("eco") else ""
    if category == "Book":
        options = (
            f"Theory: {name}{eco} — this move follows a recognised opening line. {plan}",
            f"This is a book continuation of {name}{eco}. {plan}",
            f"The database recognises this position as {name}{eco}; the usual plan is: {plan}",
        )
    else:
        options = (
            f"Opening: {name}{eco}. {plan}",
            f"The game has entered {name}{eco}. {plan}",
            f"This position belongs to {name}{eco}; strategically, {plan[:1].lower() + plan[1:]}",
        )
    return _variant(options, board_before, move, "opening-context")


def _variant(options, board, move, salt=""):
    """Choose a stable wording variant, avoiding random review-to-review text."""
    key = f"{board.fen()}|{move.uci()}|{salt}"
    index = sum((i + 1) * ord(char) for i, char in enumerate(key)) % len(options)
    return options[index]


def _material_balance(board: chess.Board, color: chess.Color) -> float:
    total = 0.0
    for piece_type, value in PIECE_VALUES.items():
        if piece_type == chess.KING:
            continue
        total += len(board.pieces(piece_type, color)) * value
        total -= len(board.pieces(piece_type, not color)) * value
    return total


def _material_delta(board_before, pv, color, max_plies=12):
    line = board_before.copy()
    before = _material_balance(line, color)
    plies = 0
    for candidate in list(pv or [])[:max_plies]:
        if candidate not in line.legal_moves:
            break
        line.push(candidate)
        plies += 1
        if line.is_game_over():
            break
    return _material_balance(line, color) - before, plies


def _captured_piece(board, move):
    if board.is_en_passant(move):
        return chess.Piece(chess.PAWN, not board.turn)
    return board.piece_at(move.to_square)


def _capture_events(board_before, pv, mover, max_plies=12):
    """List captured mover pieces on the supplied legal line, most valuable first."""
    line = board_before.copy()
    events = []
    for ply, candidate in enumerate(list(pv or [])[:max_plies], start=1):
        if candidate not in line.legal_moves:
            break
        moving_color = line.turn
        captured = _captured_piece(line, candidate) if line.is_capture(candidate) else None
        if captured is not None and captured.color == mover and moving_color != mover:
            events.append({
                "piece_type": captured.piece_type,
                "ply": ply,
                "square": candidate.to_square,
                "move": candidate,
            })
        line.push(candidate)
        if line.is_game_over():
            break
    return sorted(events, key=lambda event: PIECE_VALUES.get(event["piece_type"], 0), reverse=True)


def _target_piece_names(board, squares, color):
    targets = []
    seen = set()
    for square in squares:
        piece = board.piece_at(square)
        if piece is None or piece.color == color or square in seen:
            continue
        # A fork should primarily involve meaningful targets, not several pawns.
        if piece.piece_type not in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING):
            continue
        targets.append((PIECE_VALUES[piece.piece_type], piece.piece_type, square))
        seen.add(square)
    return sorted(targets, reverse=True)


def _fork_created_by_move(board_before, move):
    """Detect an engine-PV double attack by the piece that just moved."""
    if move not in board_before.legal_moves or move.drop is not None:
        return None
    line = board_before.copy()
    mover = line.turn
    line.push(move)
    piece = line.piece_at(move.to_square)
    if piece is None or piece.color != mover or piece.piece_type == chess.KING:
        return None
    # A pinned piece's pseudo-attacks can be misleading as a tactical claim.
    try:
        if line.is_pinned(mover, move.to_square):
            return None
    except (ValueError, AssertionError):
        pass
    attacked = line.attacks(move.to_square)
    targets = _target_piece_names(line, attacked, mover)
    valuable_targets = [target for target in targets if target[1] in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)]

    # A check plus an attacked major piece is a forcing king fork.
    if line.is_check() and valuable_targets:
        major = valuable_targets[0]
        return {
            "kind": "king_fork",
            "targets": [chess.KING, major[1]],
            "target_squares": [line.king(not mover), major[2]],
            "attacker": piece.piece_type,
            "move": move,
        }
    # Otherwise require two non-pawn targets, including at least one major piece.
    if len(valuable_targets) >= 2:
        selected = valuable_targets[:2]
        return {
            "kind": "fork",
            "targets": [target[1] for target in selected],
            "target_squares": [target[2] for target in selected],
            "attacker": piece.piece_type,
            "move": move,
        }
    return None


def _scan_pv_for_tactic(board_before, pv, attacker_color, max_plies=10):
    """Find the first clear fork, discovered check, or absolute pin in a legal PV."""
    line = board_before.copy()
    for ply, candidate in enumerate(list(pv or [])[:max_plies], start=1):
        if candidate not in line.legal_moves:
            break
        moving_color = line.turn
        before = line.copy()
        moving_piece = line.piece_at(candidate.from_square)
        line.push(candidate)

        if moving_color == attacker_color:
            fork = _fork_created_by_move(before, candidate)
            if fork:
                fork["ply"] = ply
                return fork

            # Check whether moving a blocker unveiled check from another piece.
            if line.is_check():
                checkers = list(line.checkers())
                direct_check = False
                if moving_piece is not None and line.piece_at(candidate.to_square):
                    direct_check = line.king(not attacker_color) in line.attacks(candidate.to_square)
                if checkers and not direct_check:
                    return {
                        "kind": "discovered_check",
                        "attacker": moving_piece.piece_type if moving_piece else chess.PAWN,
                        "move": candidate,
                        "ply": ply,
                    }

            # A blocker can also uncover a rook/bishop/queen attack on a major piece.
            for target_type in (chess.QUEEN, chess.ROOK):
                for target_square in line.pieces(target_type, not attacker_color):
                    if before.is_attacked_by(attacker_color, target_square):
                        continue
                    newly_revealed = False
                    for attacker_square in line.attackers(attacker_color, target_square):
                        if attacker_square == candidate.to_square:
                            continue
                        slider = line.piece_at(attacker_square)
                        if (
                            slider is not None
                            and slider.piece_type in (chess.BISHOP, chess.ROOK, chess.QUEEN)
                            and before.piece_at(attacker_square) == slider
                        ):
                            newly_revealed = True
                            break
                    if newly_revealed:
                        return {
                            "kind": "discovered_attack",
                            "target": target_type,
                            "target_square": target_square,
                            "move": candidate,
                            "ply": ply,
                        }

            # Absolute pins of valuable enemy pieces are a useful, conservative motif.
            for square in chess.SQUARES:
                piece = line.piece_at(square)
                if piece is None or piece.color == attacker_color:
                    continue
                if piece.piece_type not in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
                    continue
                try:
                    was_pinned = before.piece_at(square) == piece and before.is_pinned(piece.color, square)
                    if line.is_pinned(piece.color, square) and not was_pinned:
                        return {
                            "kind": "pin",
                            "target": piece.piece_type,
                            "target_square": square,
                            "move": candidate,
                            "ply": ply,
                        }
                except (ValueError, AssertionError):
                    continue
        if line.is_game_over():
            break
    return None


def _motif_sentence(motif, board_before, move, relation="creates"):
    if not motif:
        return None
    attacker = _piece_name(motif.get("attacker", chess.KNIGHT))
    if motif["kind"] in ("fork", "king_fork"):
        names = [_piece_name(piece_type) for piece_type in motif.get("targets", [])]
        target_text = " and ".join(names) if names else "valuable pieces"
        later_in_line = int(motif.get("ply", 1)) > 1
        captured_type = motif.get("captured_type")
        if captured_type is not None:
            captured_name = _piece_name(captured_type)
            cost_types = motif.get("net_costs", [])
            cost_phrase = _piece_collection(cost_types)
            cost_suffix = f" at the cost of {cost_phrase}" if cost_phrase else ""
            if relation == "allows":
                options = [
                    f"Allows a {attacker} fork against your {target_text}, winning your {captured_name}{cost_suffix}.",
                    f"The opponent forks your {target_text}; the line wins your {captured_name}{cost_suffix}.",
                ]
            elif relation == "misses":
                options = [
                    f"Misses a {attacker} fork against the opponent's {target_text}, which wins the {captured_name}{cost_suffix}.",
                    f"The best line forks the opponent's {target_text} and wins the {captured_name}{cost_suffix}.",
                ]
            else:
                options = [
                    f"Forks the opponent's {target_text}, winning the {captured_name}{cost_suffix} in the main line.",
                    f"The {attacker} fork attacks the opponent's {target_text} and wins the {captured_name}{cost_suffix}.",
                ]
            return _variant(options, board_before, move, motif["kind"] + relation + "captured")
        if relation == "misses":
            if later_in_line:
                options = [
                    f"Misses the chance to set up a {attacker} fork against the {target_text}.",
                    f"The best continuation eventually creates a {attacker} fork against the {target_text}.",
                    f"A tactical sequence can fork the {target_text} with a {attacker}, but this move misses it.",
                ]
            else:
                options = [
                    f"Misses a tactical chance to fork the {target_text} with a {attacker}.",
                    f"The best line uses a {attacker} fork against the {target_text}.",
                    f"A {attacker} fork against the {target_text} was available, but this move overlooks it.",
                ]
        elif relation == "allows":
            if later_in_line:
                options = [
                    f"Allows the opponent's continuation to set up a {attacker} fork against your {target_text}.",
                    f"The main line gives the opponent a route to a {attacker} fork against your {target_text}.",
                    f"A later double attack targets your {target_text} in the opponent's best line.",
                ]
            else:
                options = [
                    f"Allows a {attacker} fork against your {target_text}.",
                    f"The opponent's line forks your {target_text} with a {attacker}.",
                    f"This gives the opponent a double attack on your {target_text}.",
                ]
        else:
            if later_in_line:
                options = [
                    f"Sets up a {attacker} fork against the {target_text} later in the main line.",
                    f"The continuation prepares a tactical double attack on the {target_text}.",
                    f"The engine's line eventually forks the {target_text} with a {attacker}.",
                ]
            else:
                options = [
                    f"Creates a {attacker} fork against the {target_text}.",
                    f"The move attacks the {target_text} at the same time with a {attacker}.",
                    f"A tactical double attack targets the {target_text}.",
                ]
        return _variant(options, board_before, move, motif["kind"] + relation)

    later_in_line = int(motif.get("ply", 1)) > 1

    if motif["kind"] == "discovered_check":
        if relation == "allows":
            options = [
                "Allows the opponent to uncover a discovered check against your king.",
                "The opponent's line reveals a check from a second piece.",
                "Your move permits a discovered check that forces the king to respond.",
            ]
        elif relation == "misses":
            options = [
                "Misses a line that uncovers a discovered check.",
                "The best continuation reveals a check from a second piece.",
                "A discovered check was available, but this move overlooks it.",
            ]
        elif later_in_line:
            options = [
                "The main line later uncovers a discovered check.",
                "Sets up a sequence that reveals a check from a second piece.",
                "The continuation prepares a discovered attack on the king.",
            ]
        else:
            options = [
                "Uncovers a discovered check and forces the king to respond.",
                "Moves out of the way to reveal a check from a second piece.",
                "The move opens a discovered attack on the king.",
            ]
        return _variant(options, board_before, move, "discovered-check" + relation)

    if motif["kind"] == "discovered_attack":
        target = _piece_name(motif.get("target", chess.QUEEN))
        captured_type = motif.get("captured_type")
        if captured_type is not None:
            captured = _piece_name(captured_type)
            cost_types = motif.get("net_costs", [])
            cost_phrase = _piece_collection(cost_types)
            cost_suffix = f" at the cost of {cost_phrase}" if cost_phrase else ""
            if relation == "allows":
                return f"Allows a discovered attack that wins your {captured}{cost_suffix} in the main line."
            if relation == "misses":
                return f"Misses a discovered attack that wins the opponent's {captured}{cost_suffix} in the best line."
            return f"Uncovers a discovered attack on the {target} and wins the {captured}{cost_suffix} in the main line."
        if relation == "misses":
            options = [
                f"Misses a line that uncovers an attack on the {target}.",
                f"The best continuation reveals a long-range attack against the {target}.",
                f"A discovered attack on the {target} was available, but this move overlooks it.",
            ]
        elif relation == "allows":
            options = [
                f"Allows a discovered attack on your {target}.",
                f"The opponent's line uncovers a rook, bishop, or queen attack on your {target}.",
                f"Your move lets the opponent open a long-range attack against your {target}.",
            ]
        elif later_in_line:
            options = [
                f"The main line later uncovers an attack on the {target}.",
                f"Sets up a line that reveals a rook, bishop, or queen attack on the {target}.",
                f"The continuation prepares a long-range attack against the {target}.",
            ]
        else:
            options = [
                f"Opens a discovered attack on the {target}.",
                f"Moves the blocker and reveals a rook, bishop, or queen attack on the {target}.",
                f"Uncovers a long-range attack against the opponent's {target}.",
            ]
        return _variant(options, board_before, move, "discovered-attack" + relation)

    if motif["kind"] == "pin":
        name = _piece_name(motif.get("target", chess.KNIGHT))
        captured_type = motif.get("captured_type")
        if captured_type is not None:
            captured = _piece_name(captured_type)
            cost_types = motif.get("net_costs", [])
            cost_phrase = _piece_collection(cost_types)
            cost_suffix = f" at the cost of {cost_phrase}" if cost_phrase else ""
            if relation == "allows":
                return f"Allows a pin that leads to the loss of your {captured}{cost_suffix}."
            if relation == "misses":
                return f"Misses a pin that wins the opponent's {captured}{cost_suffix} in the best line."
            return f"Pins the opponent's {name}, and the main line wins the {captured}{cost_suffix}."
        if relation == "misses":
            options = [
                f"Misses a line that pins the {name} to the king.",
                f"The best continuation absolutely pins the opponent's {name}.",
                f"A pin against the {name} was available, but this move overlooks it.",
            ]
        elif relation == "allows":
            options = [
                f"Allows the opponent to pin your {name} to the king.",
                f"The move lets the opponent create an absolute pin on your {name}.",
                f"Your {name} becomes pinned to the king in the opponent's main line.",
            ]
        elif later_in_line:
            options = [
                f"The main line later pins the opponent's {name} to the king.",
                f"Sets up an absolute pin against the {name}.",
                f"The continuation prepares a pin that restricts the opponent's {name}.",
            ]
        else:
            options = [
                f"Pins the opponent's {name} to its king.",
                f"Leaves the opponent's {name} absolutely pinned to the king.",
                f"Creates a pin that restricts the opponent's {name}.",
            ]
        return _variant(options, board_before, move, "pin" + relation)
    return None


def _pawn_structure_weakness(board, color):
    file_counts = [0] * 8
    for square in board.pieces(chess.PAWN, color):
        file_counts[chess.square_file(square)] += 1
    doubled = sum(max(0, count - 1) for count in file_counts)
    isolated = 0
    for file_idx, count in enumerate(file_counts):
        if not count:
            continue
        has_neighbor = (
            (file_idx > 0 and file_counts[file_idx - 1] > 0)
            or (file_idx < 7 and file_counts[file_idx + 1] > 0)
        )
        if not has_neighbor:
            isolated += count
    return doubled + 0.5 * isolated


def _hanging_major_piece(board_after, mover):
    """Return a major piece currently attacked by the opponent, if clearly loose."""
    enemy = not mover
    for piece_type in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
        for square in board_after.pieces(piece_type, mover):
            attackers = board_after.attackers(enemy, square)
            if not attackers:
                continue
            defenders = board_after.attackers(mover, square)
            # Only say "left hanging" when attackers outnumber defenders.
            if len(attackers) > len(defenders):
                return piece_type
    return None



def _line_material_report(board_before, pv, color, max_plies=16):
    """Summarise material actually exchanged along a legal principal variation.

    Captures are counted for both sides and the final material balance is checked
    before we claim that a specific piece was won or lost. This avoids calling a
    queen exchange a queen blunder merely because the queen appeared in the PV.
    """
    line = board_before.copy()
    before = _material_balance(line, color)
    won, lost = [], []
    plies = 0
    promotions = []
    # Track promoted pawns by square, so a promoted queen that is later captured
    # is not falsely reported as losing an original queen (the net loss is the pawn).
    promoted_origins = {}
    for ply, candidate in enumerate(list(pv or [])[:max_plies], start=1):
        if candidate not in line.legal_moves:
            break
        moving_color = line.turn
        moving_origin = promoted_origins.pop(candidate.from_square, None)
        victim_promoted_origin = promoted_origins.pop(candidate.to_square, None)
        victim = _captured_piece(line, candidate) if line.is_capture(candidate) else None
        if victim is not None and victim.color != moving_color:
            effective_victim_type = chess.PAWN if victim_promoted_origin is not None else victim.piece_type
            event = {
                "piece_type": effective_victim_type,
                "square": candidate.to_square,
                "ply": ply,
                "move": candidate,
            }
            (won if moving_color == color else lost).append(event)
        if candidate.promotion is not None:
            promotions.append({"piece_type": candidate.promotion, "square": candidate.to_square, "ply": ply, "color": moving_color})
        line.push(candidate)
        if candidate.promotion is not None:
            promoted_origins[candidate.to_square] = chess.PAWN
        elif moving_origin is not None:
            promoted_origins[candidate.to_square] = moving_origin
        plies += 1
        if line.is_game_over():
            break

    from collections import Counter
    won_counts = Counter(event["piece_type"] for event in won)
    lost_counts = Counter(event["piece_type"] for event in lost)
    net_counts = won_counts.copy()
    net_counts.subtract(lost_counts)
    net_gains = []
    net_losses = []
    for piece_type, count in net_counts.items():
        if count > 0:
            net_gains.extend([piece_type] * count)
        elif count < 0:
            net_losses.extend([piece_type] * (-count))

    return {
        "net": _material_balance(line, color) - before,
        "plies": plies,
        "won": won,
        "lost": lost,
        "net_gains": sorted(net_gains, key=lambda pt: PIECE_VALUES.get(pt, 0), reverse=True),
        "net_losses": sorted(net_losses, key=lambda pt: PIECE_VALUES.get(pt, 0), reverse=True),
        "promotions": promotions,
        "final_board": line,
    }


def _piece_collection(types):
    """Render a short, grammatically useful English list of piece names."""
    from collections import Counter
    counts = Counter(types or [])
    parts = []
    for piece_type in sorted(counts, key=lambda pt: PIECE_VALUES.get(pt, 0), reverse=True):
        name = _piece_name(piece_type)
        count = counts[piece_type]
        if count == 1:
            parts.append(f"a {name}")
        elif name == "pawn":
            parts.append(f"{count} pawns")
        else:
            parts.append(f"{count} {name}s")
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return ", ".join(parts[:-1]) + f", and {parts[-1]}"


def _owned_piece_collection(types):
    """Render material lost by the player whose turn it was at the root."""
    from collections import Counter
    counts = Counter(types or [])
    if not counts:
        return ""
    parts = []
    ordered = sorted(counts, key=lambda pt: PIECE_VALUES.get(pt, 0), reverse=True)
    for piece_type in ordered:
        name = _piece_name(piece_type)
        count = counts[piece_type]
        if name == "pawn":
            parts.append(f"{count} of your pawns" if count > 1 else "your pawn")
        elif count == 1:
            parts.append(f"your {name}")
        else:
            parts.append(f"{count} of your {name}s")
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return ", ".join(parts[:-1]) + f", and {parts[-1]}"


def _material_consequence(report, relation="actual", board_before=None, move=None):
    """Explain only material swings confirmed by the end of the supplied PV."""
    if not report:
        return None
    net = float(report.get("net", 0.0))
    gains = report.get("net_gains", [])
    losses = report.get("net_losses", [])

    def choose(options, salt):
        if board_before is not None and move is not None:
            return _variant(options, board_before, move, salt)
        return options[0]

    if net <= -0.8 and losses:
        lost_text = _owned_piece_collection(losses)
        gained_text = _piece_collection(gains)
        if gained_text:
            return choose([
                f"The main line loses {lost_text}, winning only {gained_text} in return.",
                f"The engine's continuation costs you {lost_text}; you win only {gained_text}.",
                f"You lose {lost_text} in the best line and recover only {gained_text}.",
            ], "material-loss-" + lost_text + gained_text)
        return choose([
            f"The main line costs you {lost_text}.",
            f"The best continuation leaves you without {lost_text}.",
            f"You lose {lost_text} in the engine's main line.",
        ], "material-loss-" + lost_text)

    if net >= 0.8 and gains:
        # If the line wins material but also gives something up, state the exchange.
        if losses:
            gained_text = _piece_collection(gains)
            lost_text = _owned_piece_collection(losses)
            return choose([
                f"Wins {gained_text} while giving up {lost_text} in return.",
                f"The main line wins {gained_text}, but costs you {lost_text}.",
                f"Comes out ahead: wins {gained_text} at the cost of {lost_text}.",
            ], "material-exchange-" + gained_text + lost_text)
        # Require a net material gain, not simply that the target was captured once.
        if net >= 5.5 and chess.QUEEN in gains:
            options = [
                "Wins the opponent's queen in the main line.",
                "The main line wins the opponent's queen.",
                "The engine's continuation wins a queen outright.",
            ]
            return choose(options, "material-win-queen")
        if net >= 3.2 and chess.ROOK in gains:
            return choose([
                "Wins the opponent's rook in the main line.",
                "The best continuation wins a rook.",
                "Comes out a rook ahead in the engine's main line.",
            ], "material-win-rook")
        if net >= 2.2 and any(pt in gains for pt in (chess.KNIGHT, chess.BISHOP)):
            minor = next(pt for pt in gains if pt in (chess.KNIGHT, chess.BISHOP))
            if net >= 3.0:
                return choose([
                    f"Wins the opponent's {_piece_name(minor)} in the main line.",
                    f"The continuation wins a {_piece_name(minor)}.",
                    f"The engine's line comes out a {_piece_name(minor)} ahead.",
                ], "material-win-" + _piece_name(minor))
            return choose([
                f"Wins material: the line comes out a {_piece_name(minor)} ahead.",
                f"The continuation gains a {_piece_name(minor)}'s worth of material.",
            ], "material-win-minor")
        if chess.PAWN in gains:
            count = sum(1 for pt in gains if pt == chess.PAWN)
            if count == 1:
                return choose([
                    "Wins a pawn in the main line.",
                    "The continuation picks up a pawn.",
                    "Comes out a pawn ahead in the engine's line.",
                ], "material-win-pawn")
            return choose([
                f"Wins {count} pawns in the main line.",
                f"The best continuation wins {count} pawns.",
            ], "material-win-pawns")
    return None


def _relative_material_opportunity(board_before, actual_line, best_line, mover):
    """Describe a concrete piece the played move misses compared with the best PV."""
    actual = _line_material_report(board_before, actual_line, mover)
    best = _line_material_report(board_before, best_line, mover)
    if best["net"] - actual["net"] < 1.5:
        return None
    from collections import Counter
    best_counts = Counter(best["net_gains"])
    actual_counts = Counter(actual["net_gains"])
    missing = []
    for piece_type, count in best_counts.items():
        missing.extend([piece_type] * max(0, count - actual_counts.get(piece_type, 0)))
    if missing:
        target = _piece_name(sorted(missing, key=lambda pt: PIECE_VALUES.get(pt, 0), reverse=True)[0])
        if target == "pawn":
            return "Misses a chance to win a pawn in the best continuation."
        return f"Misses a chance to win the opponent's {target} in the best continuation."
    if best["net"] - actual["net"] >= 3.0:
        return "Misses a materially stronger continuation; the best line wins substantially more material."
    return None


def _annotate_tactic_outcome(board_before, pv, motif, attacker_color):
    """Add the exact fork/pin target later captured in the engine's own PV."""
    if not motif:
        return motif
    motif_ply = int(motif.get("ply", 1))
    target_squares = set(motif.get("target_squares", []))
    if motif.get("target_square") is not None:
        target_squares.add(motif["target_square"])
    target_types = set(motif.get("targets", []))
    if motif.get("target") is not None:
        target_types.add(motif["target"])

    line = board_before.copy()
    for ply, candidate in enumerate(list(pv or [])[:16], start=1):
        if candidate not in line.legal_moves:
            break
        if ply > motif_ply and line.turn == attacker_color and line.is_capture(candidate):
            victim = _captured_piece(line, candidate)
            if victim is not None and victim.color != attacker_color:
                same_target_square = not target_squares or candidate.to_square in target_squares
                if same_target_square and victim.piece_type in target_types:
                    motif["captured_type"] = victim.piece_type
                    motif["captured_square"] = candidate.to_square
                    break
        line.push(candidate)
        if line.is_game_over():
            break
    if motif.get("captured_type") is not None:
        report = _line_material_report(board_before, pv, attacker_color)
        if report["net"] >= 1.5:
            motif["net_costs"] = report["net_losses"]
    return motif


def _pawn_structure_profile(board, color):
    """Identify specific doubled, isolated and passed pawns by square/file."""
    pawns = list(board.pieces(chess.PAWN, color))
    enemy_pawns = list(board.pieces(chess.PAWN, not color))
    file_map = {file_index: [] for file_index in range(8)}
    for square in pawns:
        file_map[chess.square_file(square)].append(square)

    doubled_files = {file_index for file_index, squares in file_map.items() if len(squares) > 1}
    isolated = set()
    for square in pawns:
        file_index = chess.square_file(square)
        has_neighbour = (
            (file_index > 0 and file_map[file_index - 1])
            or (file_index < 7 and file_map[file_index + 1])
        )
        if not has_neighbour:
            isolated.add(square)

    passed = set()
    for square in pawns:
        file_index = chess.square_file(square)
        rank_index = chess.square_rank(square)
        has_blocking_enemy_pawn = False
        for enemy_square in enemy_pawns:
            enemy_file = chess.square_file(enemy_square)
            enemy_rank = chess.square_rank(enemy_square)
            ahead = enemy_rank > rank_index if color == chess.WHITE else enemy_rank < rank_index
            if ahead and abs(enemy_file - file_index) <= 1:
                has_blocking_enemy_pawn = True
                break
        if not has_blocking_enemy_pawn:
            passed.add(square)
    return {
        "file_map": file_map,
        "doubled_files": doubled_files,
        "isolated": isolated,
        "passed": passed,
    }


def _pawn_structure_comment(board_before, move, mover, *, bad_move=False, missed=False):
    """Return a specific pawn-structure consequence caused immediately by a move."""
    if move not in board_before.legal_moves:
        return None
    before_profile = _pawn_structure_profile(board_before, mover)
    after_board = board_before.copy()
    after_board.push(move)
    after_profile = _pawn_structure_profile(after_board, mover)
    file_names = "abcdefgh"

    new_passed = after_profile["passed"] - before_profile["passed"]
    if move.from_square in before_profile["passed"] and move.to_square in after_profile["passed"]:
        new_passed.discard(move.to_square)
    if new_passed and not bad_move:
        square = max(new_passed, key=lambda sq: chess.square_rank(sq) if mover == chess.WHITE else 7 - chess.square_rank(sq))
        return f"Creates a passed pawn on the {file_names[chess.square_file(square)]}-file ({chess.square_name(square)})."

    if not bad_move:
        return None

    new_doubled = after_profile["doubled_files"] - before_profile["doubled_files"]
    if new_doubled:
        file_index = min(new_doubled)
        return f"Creates doubled pawns on the {file_names[file_index]}-file."

    newly_isolated = after_profile["isolated"] - before_profile["isolated"]
    if newly_isolated:
        # Prefer describing the pawn that was actually moved when it is the new weakness.
        square = move.to_square if move.to_square in newly_isolated else min(newly_isolated)
        return f"Leaves your pawn on {chess.square_name(square)} isolated."
    return None

def _explain_move_core(board_before: chess.Board, move: chess.Move, ev: dict, category: str) -> str:
    """Create a concise, varied comment grounded in the engine's evaluated lines."""
    best_move = ev.get("best_move")
    if best_move is None or best_move not in board_before.legal_moves:
        return "No reliable explanation: the engine could not settle on a best move."

    mover = board_before.turn
    best_cp = float(ev.get("best_cp", 0.0))
    actual_cp = float(ev.get("actual_cp", 0.0))
    best_wp = float(ev.get("best_wp", 50.0))
    actual_wp = float(ev.get("actual_wp", 50.0))
    cp_drop = max(0.0, best_cp - actual_cp)
    wp_drop = max(0.0, best_wp - actual_wp)
    is_best = move == best_move

    board_after = board_before.copy()
    board_after.push(move)
    actual_line = [move] + list(ev.get("reply_pv") or [])
    best_line = list(ev.get("best_pv") or [best_move])

    # Mate takes priority over all other explanations and includes the exact move count.
    best_mate = ev.get("m_before")
    actual_mate = ev.get("m_after")
    mover_name = "White" if mover == chess.WHITE else "Black"
    opponent_name = "Black" if mover == chess.WHITE else "White"
    if ev.get("is_m_before") and best_mate is not None and best_mate > 0:
        if not (ev.get("is_m_after") and actual_mate is not None and actual_mate > 0):
            return f"Misses a forced mate in {best_mate}."
        if actual_mate is not None and actual_mate > best_mate:
            return f"Mate in {best_mate} for {mover_name} was available; this line still mates, but only in {actual_mate}."
    if ev.get("is_m_after") and actual_mate is not None:
        if actual_mate > 0:
            return _variant([
                f"There is a forced mate in {actual_mate} for {mover_name}.",
                f"This line forces mate in {actual_mate} for {mover_name}.",
                f"The engine finds mate in {actual_mate} for {mover_name}.",
            ], board_before, move, "mate")
        if actual_mate < 0 and not (ev.get("is_m_before") and best_mate is not None and best_mate < 0):
            return f"Allows {opponent_name} to force mate in {abs(actual_mate)}."

    # Look for concrete tactics in the actual principal variation first.
    if cp_drop >= 45.0 or wp_drop >= 3.0:
        opponent_tactic = _scan_pv_for_tactic(board_before, actual_line, not mover, max_plies=8)
        if opponent_tactic:
            opponent_tactic = _annotate_tactic_outcome(board_before, actual_line, opponent_tactic, not mover)
            sentence = _motif_sentence(opponent_tactic, board_before, move, relation="allows")
            if sentence:
                return sentence

        actual_material = _line_material_report(board_before, actual_line, mover)
        best_material = _line_material_report(board_before, best_line, mover)
        material_gap = actual_material["net"] - best_material["net"]
        if material_gap <= -0.8 and actual_material["net"] <= -0.8:
            concrete_loss = _material_consequence(actual_material, board_before=board_before, move=move)
            if concrete_loss:
                return concrete_loss

        hanging = _hanging_major_piece(board_after, mover)
        if hanging is not None:
            name = _piece_name(hanging)
            return _variant([
                f"Leaves your {name} under attack; a tactical response is needed.",
                f"Your {name} becomes vulnerable to a tactical capture.",
                f"The move allows a profitable attack against your {name}.",
            ], board_before, move, "hanging-" + name)

        actual_delta, actual_plies = _material_delta(board_before, actual_line, mover)
        best_delta, best_plies = _material_delta(board_before, best_line, mover)
        if min(actual_plies, best_plies) >= 4 and actual_delta - best_delta <= -6.5:
            return "The principal variation loses a queen's worth of material without enough compensation."
        if min(actual_plies, best_plies) >= 4 and actual_delta - best_delta <= -3.5:
            return "The main line leaves you down a rook or equivalent material."
        if min(actual_plies, best_plies) >= 4 and actual_delta - best_delta <= -1.5:
            return _variant([
                "The main line loses a piece and leaves you materially worse.",
                "The opponent can emerge a minor piece up after the best continuation.",
                "This line concedes a piece without enough compensation.",
            ], board_before, move, "material-loss")

    # If the move is inferior, explain the strongest missed tactical resource.
    best_tactic = _scan_pv_for_tactic(board_before, best_line, mover, max_plies=8)
    if not is_best and (cp_drop >= 25.0 or wp_drop >= 1.5) and best_tactic:
        best_tactic = _annotate_tactic_outcome(board_before, best_line, best_tactic, mover)
        sentence = _motif_sentence(best_tactic, board_before, move, relation="misses")
        if sentence:
            return sentence

    # Tactical motifs on the move itself, or prepared later in the verified PV.
    if is_best:
        if best_tactic and int(best_tactic.get("ply", 1)) > 1:
            best_tactic = _annotate_tactic_outcome(board_before, best_line, best_tactic, mover)
            sentence = _motif_sentence(best_tactic, board_before, move, relation="creates")
            if sentence:
                return sentence
        direct_fork = _fork_created_by_move(board_before, move)
        if direct_fork:
            direct_fork["ply"] = 1
            direct_fork = _annotate_tactic_outcome(board_before, actual_line, direct_fork, mover)
            sentence = _motif_sentence(direct_fork, board_before, move, relation="creates")
            if sentence:
                return sentence
        if board_after.is_check() and cp_drop < 45.0:
            return _variant([
                "A useful check that keeps the position under control.",
                "Checks the king while preserving the evaluation.",
                "Forces the king to respond without giving up the advantage.",
            ], board_before, move, "useful-check")

    # Sacrifices are described only when the evaluator explicitly detected one.
    # Name the sacrificed piece from the actual PV instead of saying only "material".
    if ev.get("sacrifice_verified"):
        sacrifice_report = _line_material_report(board_before, actual_line, mover)
        sacrificed_type = next(
            (event["piece_type"] for event in sacrifice_report["lost"]
             if event["piece_type"] not in (chess.PAWN, chess.KING)),
            None,
        )
        sacrificed_phrase = f"your {_piece_name(sacrificed_type)}" if sacrificed_type else "material"
        gained_phrase = _piece_collection(sacrifice_report["net_gains"])
        if cp_drop <= 45.0 and wp_drop <= 1.5 and actual_cp >= -50.0:
            if gained_phrase and sacrifice_report["net"] >= 0.8:
                return f"The sacrifice of {sacrificed_phrase} is sound: the main line wins {gained_phrase} in return."
            if actual_cp >= 150.0:
                return f"Sound sacrifice of {sacrificed_phrase}; the engine confirms a winning attack as compensation."
            return f"Sound sacrifice of {sacrificed_phrase}; the resulting activity compensates for the material."
        if cp_drop >= 90.0 or wp_drop >= 5.0:
            return f"The sacrifice of {sacrificed_phrase} is unsound: the engine's line shows insufficient compensation."

    # Material gains are described from the actual captures, not only a vague score gap.
    actual_material = _line_material_report(board_before, actual_line, mover)
    best_material = _line_material_report(board_before, best_line, mover)
    if is_best and cp_drop < 60.0:
        gain_comment = _material_consequence(actual_material, board_before=board_before, move=move)
        if gain_comment and actual_material["net"] > 0:
            return gain_comment
    elif not is_best and cp_drop >= 25.0:
        missed_material = _relative_material_opportunity(board_before, actual_line, best_line, mover)
        if missed_material:
            return missed_material

    # Pawn-structure comments identify the actual file/square rather than naming
    # a generic weakness. Tactical and material consequences above take priority.
    moved_piece = board_before.piece_at(move.from_square)
    if moved_piece and moved_piece.piece_type == chess.PAWN:
        structure_comment = _pawn_structure_comment(
            board_before, move, mover, bad_move=(cp_drop >= 30.0 or wp_drop >= 2.0)
        )
        if structure_comment:
            return structure_comment

    if not is_best and (cp_drop >= 25.0 or wp_drop >= 1.5):
        best_piece = board_before.piece_at(best_move.from_square)
        if best_piece and best_piece.piece_type == chess.PAWN:
            best_structure = _pawn_structure_comment(board_before, best_move, mover, bad_move=False, missed=True)
            if best_structure and best_structure.startswith("Creates a passed pawn"):
                return "Misses the chance to create" + best_structure[len("Creates"):]

    # Threats against the queen can be visible even if the line does not capture it yet.
    if not is_best and cp_drop >= 50.0:
        queen_squares = list(board_after.pieces(chess.QUEEN, mover))
        for square in queen_squares:
            if board_after.attackers(not mover, square):
                return _variant([
                    "Leaves your queen under direct attack.",
                    "The move allows an attack on your queen with tempo.",
                    "Your queen becomes a tactical target after this move.",
                ], board_before, move, "queen-attacked")

    if move.promotion is not None and cp_drop < 45.0:
        return _variant([
            "Promotes a pawn while keeping the position sound.",
            "The promotion converts the passed pawn without spoiling the evaluation.",
            "Turns the pawn into a queen and keeps the advantage.",
        ], board_before, move, "promotion")

    # More varied evaluation-aware descriptions when no concrete motif is supported.
    if is_best:
        if category == "Great":
            return _variant([
                "Finds the critical move that preserves the advantage.",
                "A precise move: it keeps the position on the engine's best track.",
                "The key resource in this position; the advantage is maintained.",
            ], board_before, move, "great")
        if best_wp <= 35.0:
            return _variant([
                "Best practical defence, though the position remains difficult.",
                "The most stubborn defence available; the position is still worse.",
                "Keeps the deficit as small as the engine can manage.",
            ], board_before, move, "defence")
        if best_wp >= 85.0:
            return _variant([
                "Maintains a winning position without a major concession.",
                "Keeps the decisive advantage and avoids counterplay.",
                "A clean continuation that preserves the winning evaluation.",
            ], board_before, move, "winning")
        return _variant([
            "Preserves the engine's best evaluation.",
            "The most accurate continuation in this position.",
            "Keeps the position on the strongest available line.",
            "Maintains the balance and avoids giving the opponent a new target.",
            "Keeps the position coordinated while preserving the engine's preferred evaluation.",
            "Chooses the most precise continuation without creating a new weakness.",
            "Maintains the position's key features and leaves the opponent with no clear improvement.",
        ], board_before, move, "best-general")

    if cp_drop <= 25.0 and wp_drop < 1.5:
        return _variant([
            "A sound alternative; the position stays close to the best line.",
            "Nearly as good as the engine's first choice; the evaluation barely changes.",
            "A reasonable move that keeps the position almost unchanged.",
            "The engine prefers another move, but this one keeps the position playable.",
            "A practical alternative: it gives up very little and keeps the position stable.",
            "The difference from the top move is small; the main plans remain available.",
        ], board_before, move, "sound-alternative")
    if category == "Inaccuracy":
        if best_wp >= 60.0:
            options = [
                "Gives up part of the advantage; a more forcing continuation was available.",
                "Lets some of the advantage slip, though the position remains favourable.",
                "Misses a more precise continuation and gives the opponent extra chances.",
            ]
        elif best_wp <= 40.0:
            options = [
                "Makes the defence less accurate and leaves more work to do.",
                "Gives the opponent a little more room to press the advantage.",
                "A small but meaningful concession in an already difficult position.",
            ]
        else:
            options = [
                "Surrenders a little ground; the engine finds a more accurate move.",
                "The move is playable, but slightly loosens the position.",
                "Allows a small improvement for the opponent without an immediate tactical loss.",
                "Slightly reduces your control of the position, although no immediate refutation appears.",
                "Lets the opponent improve their pieces with a little more freedom.",
            ]
        return _variant(options, board_before, move, "inaccuracy")
    if category == "Miss":
        return "A chance to gain a decisive advantage was available and slipped away."
    if category == "Mistake":
        return _variant([
            "Loses a meaningful part of the evaluation; a stronger line was available.",
            "The position becomes noticeably harder to play after this concession.",
            "Gives the opponent a significant improvement in the position.",
            "A more precise move was needed to keep the position stable.",
            "This gives the opponent a concrete way to improve their position.",
            "The move weakens your position enough that the opponent can seize the initiative.",
        ], board_before, move, "mistake")
    if category == "Blunder":
        return _variant([
            "A major evaluation drop; the position becomes much harder to defend.",
            "A serious error that changes the character of the position.",
            "The engine finds a strong punishment for this move.",
            "Gives away much of the position's value and leaves a difficult task ahead.",
            "A tactical or positional turning point: the opponent can now exploit a serious weakness.",
            "This changes the evaluation sharply and makes the remaining position much less forgiving.",
        ], board_before, move, "blunder")
    if category == "Good":
        return _variant([
            "Keeps the position playable, though a more precise move exists.",
            "A useful move, but it gives up a little compared with the best line.",
            "Solid enough, even if the engine sees a small improvement.",
            "A sensible continuation that keeps most of the position's potential intact.",
            "The move has a clear purpose, even though the engine finds a slightly better order.",
        ], board_before, move, "good")
    if category == "Excellent":
        return _variant([
            "Nearly as strong as the engine's top choice.",
            "An accurate continuation with only a negligible difference from best.",
            "A strong practical move that preserves almost all of the evaluation.",
            "Accurate play: the position remains close to the engine's preferred line.",
            "A high-quality choice that keeps the important positional features intact.",
        ], board_before, move, "excellent")
    return _variant([
        "The engine prefers a different continuation in this position.",
        "Another move keeps the position better coordinated.",
        "The position calls for a more precise move, according to the engine.",
        "The move is playable, but the engine identifies a stronger plan.",
    ], board_before, move, "fallback")


# ---------------------------------------------------------------------------
# Contextual Review commentary
# ---------------------------------------------------------------------------

_GENERIC_COMMENT_MARKERS = (
    "preserves the engine's best evaluation",
    "the most accurate continuation in this position",
    "keeps the position on the strongest available line",
    "maintains the balance and avoids giving the opponent a new target",
    "finds the critical move that preserves the advantage",
    "a precise move: it keeps the position on the engine's best track",
    "the key resource in this position; the advantage is maintained",
    "nearly as strong as the engine's top choice",
    "an accurate continuation with only a negligible difference from best",
    "a strong practical move that preserves almost all of the evaluation",
    "a reasonable move that keeps the position almost unchanged",
    "the engine prefers another move, but this one keeps the position playable",
    "loses a meaningful part of the evaluation",
    "the position becomes noticeably harder to play",
    "gives the opponent a significant improvement in the position",
    "a more precise move was needed",
    "a serious error that changes the character of the position",
    "a major evaluation drop",
    "the engine finds a strong punishment for this move",
    "keeps the position playable, though a more precise move exists",
    "the engine identifies a stronger plan",
    "a sound alternative",
    "the position stays close to the best line",
    "a useful move, but it gives up a little",
    "solid enough, even if the engine sees a small improvement",
    "surrenders a little ground",
    "lets some of the advantage slip",
    "misses a more precise continuation",
    "makes the defence less accurate",
    "gives the opponent a little more room",
    "a small but meaningful concession",
    "allows a small improvement for the opponent",
    "the engine prefers a different continuation",
    "another move keeps the position better coordinated",
    "the position calls for a more precise move",
    "the move is playable, but slightly loosens the position",
)


def _live_attackers(board, color, square):
    """Return attackers that are not absolutely pinned to their own king."""
    result = []
    for attacker_square in board.attackers(color, square):
        try:
            if board.is_pinned(color, attacker_square):
                continue
        except (ValueError, AssertionError):
            pass
        result.append(attacker_square)
    return result


def _short_square_list(squares, limit=2):
    return ", ".join(chess.square_name(square) for square in list(squares)[:limit])


def _is_passed_pawn(board, square, color):
    """Return whether no enemy pawn can stop/capture this pawn from ahead."""
    file_index = chess.square_file(square)
    rank_index = chess.square_rank(square)
    for enemy_square in board.pieces(chess.PAWN, not color):
        enemy_file = chess.square_file(enemy_square)
        enemy_rank = chess.square_rank(enemy_square)
        if abs(enemy_file - file_index) > 1:
            continue
        if color == chess.WHITE and enemy_rank > rank_index:
            return False
        if color == chess.BLACK and enemy_rank < rank_index:
            return False
    return True


def _describe_move_purpose(board_before, move, ev=None):
    """Describe a concrete positional effect of a legal move, without guessing.

    The description is derived from the before/after board geometry. It may
    mention pressure, defence, development, central control, open files or king
    activity, but it does not claim a win unless the engine PV proves one.
    """
    if move not in board_before.legal_moves:
        return None

    mover = board_before.turn
    piece = board_before.piece_at(move.from_square)
    if piece is None:
        return None

    after = board_before.copy()
    after.push(move)
    moved_piece = after.piece_at(move.to_square)

    if board_before.is_castling(move):
        side = "kingside" if chess.square_file(move.to_square) > chess.square_file(move.from_square) else "queenside"
        return _variant([
            f"Castles {side}, improving king safety while bringing the rook closer to the middle files.",
            f"Secures the king on the {side}; king safety improves and the rook connects with the rest of the position.",
            f"Completes {side} castling: king safety improves and the rook becomes more active.",
        ], board_before, move, "castling-purpose")

    if after.is_check():
        return _variant([
            "Gives check, so the opponent must deal with the king threat before continuing their own plan.",
            "Forces an immediate king response and can gain a tempo for the next move.",
            "Uses a forcing check to interrupt the opponent's coordination.",
        ], board_before, move, "check-purpose")

    # A new attack on a valuable enemy piece is more instructive than a vague
    # statement that the moved piece became active.
    pressure = []
    for square, target in after.piece_map().items():
        if target.color == mover or target.piece_type not in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
            continue
        before_sources = set(_live_attackers(board_before, mover, square)) if board_before.piece_at(square) else set()
        after_attackers = _live_attackers(after, mover, square)
        if len(after_attackers) <= len(before_sources):
            continue
        defenders = len(_live_attackers(after, not mover, square))
        new_sources = [source for source in after_attackers if source not in before_sources]
        pressure.append((PIECE_VALUES[target.piece_type], len(after_attackers) - defenders,
                         target.piece_type, square, len(after_attackers), defenders, new_sources))
    if pressure:
        pressure.sort(key=lambda item: (item[0], item[1]), reverse=True)
        _, balance, target_type, square, attackers, defenders, new_sources = pressure[0]
        target_name = _piece_name(target_type)
        square_name = chess.square_name(square)
        discovered_slider = next((source for source in new_sources
                                  if source != move.to_square
                                  and after.piece_at(source) is not None
                                  and after.piece_at(source).piece_type in (chess.BISHOP, chess.ROOK, chess.QUEEN)), None)
        if discovered_slider is not None:
            slider = after.piece_at(discovered_slider)
            return (f"Moving the {_piece_name(piece.piece_type)} off {chess.square_name(move.from_square)} "
                    f"uncovers your {_piece_name(slider.piece_type)} on {chess.square_name(discovered_slider)} "
                    f"against the opponent's {target_name} on {square_name}.")
        if balance > 0:
            attacker_word = "attacker" if attackers == 1 else "attackers"
            defender_word = "defender" if defenders == 1 else "defenders"
            return (f"Creates a direct attack on the opponent's {target_name} at {square_name}; "
                    f"there are {attackers} {attacker_word} against {defenders} {defender_word}, "
                    "so the threat needs attention.")
        return (f"Adds another attacker to the opponent's {target_name} on {square_name}, "
                "increasing the pressure even though the target is still defended.")

    # Show when a move shores up an attacked piece by adding a defender.
    newly_protected = []
    for square, own_piece in after.piece_map().items():
        if own_piece.color != mover or own_piece.piece_type == chess.KING:
            continue
        if board_before.piece_at(square) != own_piece:
            continue
        before_enemies = len(_live_attackers(board_before, not mover, square))
        after_enemies = len(_live_attackers(after, not mover, square))
        before_friends = len(_live_attackers(board_before, mover, square))
        after_friends = len(_live_attackers(after, mover, square))
        if after_enemies and after_friends > before_friends and after_enemies >= before_enemies:
            newly_protected.append((PIECE_VALUES.get(own_piece.piece_type, 0), square, own_piece.piece_type))
    if newly_protected:
        newly_protected.sort(reverse=True)
        _, square, piece_type = newly_protected[0]
        return (f"Adds a defender to your {_piece_name(piece_type)} on {chess.square_name(square)}, "
                "making the opponent's existing pressure harder to convert into a tactic.")

    # Rook placement: distinguish open from semi-open files and the seventh rank.
    if moved_piece and moved_piece.piece_type == chess.ROOK:
        rook_file = chess.square_file(move.to_square)
        for pawn_square in after.pieces(chess.PAWN, mover):
            if chess.square_file(pawn_square) != rook_file or not _is_passed_pawn(after, pawn_square, mover):
                continue
            rook_rank = chess.square_rank(move.to_square)
            pawn_rank = chess.square_rank(pawn_square)
            behind = rook_rank < pawn_rank if mover == chess.WHITE else rook_rank > pawn_rank
            if behind:
                low_rank, high_rank = sorted((rook_rank, pawn_rank))
                blocked = any(
                    after.piece_at(chess.square(rook_file, rank)) is not None
                    for rank in range(low_rank + 1, high_rank)
                )
                if not blocked:
                    return _variant([
                            f"Places the rook behind the passed pawn on {chess.square_name(pawn_square)}, supporting its advance and promotion chances.",
                            f"Uses the rook from behind your passed pawn on {chess.square_name(pawn_square)}, the most effective way to support its advance.",
                            f"Lines the rook up behind the passer on {chess.square_name(pawn_square)} so it can advance with support.",
                        ], board_before, move, "rook-behind-passer")
        if chess.square_rank(move.to_square) == (6 if mover == chess.WHITE else 1):
            return "Invades the seventh rank with the rook, where it can attack pawns from behind and restrict the enemy king."
        file_index = chess.square_file(move.to_square)
        pawns_on_file = [
            sq for sq in chess.SQUARES
            if chess.square_file(sq) == file_index
            and (p := after.piece_at(sq)) is not None
            and p.piece_type == chess.PAWN
        ]
        friendly_pawns = [sq for sq in pawns_on_file if after.piece_at(sq).color == mover]
        enemy_pawns = [sq for sq in pawns_on_file if after.piece_at(sq).color != mover]
        if not friendly_pawns:
            file_name = chess.FILE_NAMES[file_index]
            if not enemy_pawns:
                return f"Places the rook on the open {file_name}-file, giving it a clear route toward targets on that file."
            return f"Places the rook on the semi-open {file_name}-file, where it can pressure the opponent's pawns and pieces."

    # Endgame king activity is a strategic gain, unlike early king exposure.
    if moved_piece and moved_piece.piece_type == chess.KING:
        queens_left = len(after.pieces(chess.QUEEN, chess.WHITE)) + len(after.pieces(chess.QUEEN, chess.BLACK))
        minors_and_rooks = sum(len(after.pieces(pt, color)) for pt in (chess.ROOK, chess.BISHOP, chess.KNIGHT)
                               for color in (chess.WHITE, chess.BLACK))
        if queens_left == 0 and minors_and_rooks <= 4:
            central_distance = abs(3.5 - chess.square_file(move.to_square)) + abs(3.5 - chess.square_rank(move.to_square))
            old_distance = abs(3.5 - chess.square_file(move.from_square)) + abs(3.5 - chess.square_rank(move.from_square))
            if central_distance < old_distance:
                return _variant([
                    f"Centralizes the king on {chess.square_name(move.to_square)}; it can now support passed pawns and contest key squares.",
                    f"Brings the king toward the centre on {chess.square_name(move.to_square)}, where its support matters in the endgame.",
                    f"Activates the king on {chess.square_name(move.to_square)} instead of leaving it on the edge of the endgame.",
                ], board_before, move, "king-centralization")

    # A protected knight deep in enemy territory is a stable outpost when
    # enemy pawns cannot challenge it directly.
    if moved_piece and moved_piece.piece_type == chess.KNIGHT:
        destination_rank = chess.square_rank(move.to_square)
        advanced = destination_rank >= 4 if mover == chess.WHITE else destination_rank <= 3
        pawn_defended = any(
            (after.piece_at(source) is not None
             and after.piece_at(source).piece_type == chess.PAWN)
            for source in after.attackers(mover, move.to_square)
        )
        pawn_can_challenge = any(
            move.to_square in after.attacks(enemy_pawn)
            for enemy_pawn in after.pieces(chess.PAWN, not mover)
        )
        if advanced and pawn_defended and not pawn_can_challenge:
            return (f"Establishes a supported knight outpost on {chess.square_name(move.to_square)}; "
                    "no enemy pawn attacks its square, making it difficult to challenge directly.")


    # A developing knight/bishop gains value when it leaves its home rank and
    # begins to influence the centre.
    if moved_piece and moved_piece.piece_type in (chess.KNIGHT, chess.BISHOP):
        home_rank = 0 if mover == chess.WHITE else 7
        if chess.square_rank(move.from_square) == home_rank and chess.square_rank(move.to_square) != home_rank:
            central = {chess.D4, chess.E4, chess.D5, chess.E5}
            new_central = set(after.attacks(move.to_square)) & central
            if new_central:
                targets = _short_square_list(sorted(new_central))
                return (f"Develops the {_piece_name(moved_piece.piece_type)} to {chess.square_name(move.to_square)}, "
                        f"where it now helps control {targets} and brings another piece into play.")
            return (f"Develops the {_piece_name(moved_piece.piece_type)} from {chess.square_name(move.from_square)} "
                    f"to {chess.square_name(move.to_square)}, bringing it off the back rank and closer to the action.")

    # Describe the central squares newly controlled by the moved piece.
    if moved_piece is not None:
        old_attacks = set(board_before.attacks(move.from_square))
        new_attacks = set(after.attacks(move.to_square))
        central = {chess.D4, chess.E4, chess.D5, chess.E5}
        newly_controlled = sorted(new_attacks & central - old_attacks)
        if newly_controlled:
            targets = _short_square_list(newly_controlled)
            if moved_piece.piece_type == chess.PAWN:
                return _variant([
                    f"The pawn advances to {chess.square_name(move.to_square)}, taking central space and challenging {targets}.",
                    f"Claims central space with the pawn on {chess.square_name(move.to_square)} and contests {targets}.",
                    f"Strengthens your central space; the pawn now helps control {targets}.",
                ], board_before, move, "central-pawn-space")
            return _variant([
                f"Repositions the {_piece_name(moved_piece.piece_type)} on {chess.square_name(move.to_square)} to increase control over {targets}.",
                f"Improves the {_piece_name(moved_piece.piece_type)}'s reach from {chess.square_name(move.to_square)}, adding pressure to {targets}.",
                f"Coordinates the {_piece_name(moved_piece.piece_type)} toward the centre and contests {targets}.",
            ], board_before, move, "central-piece-control")

    # If the move creates no immediately provable motif, still name the changed
    # piece and the real squares its new ray/trajectory controls.
    if moved_piece is not None:
        changed = sorted(set(after.attacks(move.to_square)) - set(board_before.attacks(move.from_square)))
        useful = [sq for sq in changed if sq not in (move.from_square, move.to_square)]
        if useful:
            targets = _short_square_list(useful)
            return (f"Repositions the {_piece_name(moved_piece.piece_type)} from {chess.square_name(move.from_square)} "
                    f"to {chess.square_name(move.to_square)}; its new line of control includes {targets}.")

    return (f"Moves the {_piece_name(piece.piece_type)} from {chess.square_name(move.from_square)} "
            f"to {chess.square_name(move.to_square)}, changing the squares it controls and the routes available to it.")


def _principal_reply_sentence(board_before, move, ev):
    """Explain a concrete consequence in the engine's reply to the played move."""
    if move not in board_before.legal_moves:
        return None
    line = [move] + list(ev.get("reply_pv") or [])
    if len(line) < 2:
        return None

    after = board_before.copy()
    after.push(move)
    reply = line[1]
    if reply not in after.legal_moves:
        return None
    reply_san = after.san(reply)
    captured = _captured_piece(after, reply) if after.is_capture(reply) else None
    after_reply = after.copy()
    after_reply.push(reply)

    if captured is not None and captured.color == board_before.turn:
        target_square = reply.to_square
        if after.is_en_passant(reply):
            target_square = reply.to_square - 8 if after.turn == chess.WHITE else reply.to_square + 8
        return (f"The engine's main reply is {reply_san}, which captures your {_piece_name(captured.piece_type)} "
                f"on {chess.square_name(target_square)}.")
    if after_reply.is_check():
        return (f"The opponent's main reply is {reply_san}, giving check and forcing your king to respond "
                "before you can continue with your plan.")

    # A quiet reply that newly attacks a rook/queen is also worth explaining.
    exposed = []
    opponent = not board_before.turn
    for square, own_piece in after_reply.piece_map().items():
        if own_piece.color != board_before.turn or own_piece.piece_type not in (chess.QUEEN, chess.ROOK):
            continue
        before_attackers = set(_live_attackers(after, opponent, square))
        after_attackers = set(_live_attackers(after_reply, opponent, square))
        if after_attackers - before_attackers:
            exposed.append((PIECE_VALUES[own_piece.piece_type], square, own_piece.piece_type))
    if exposed:
        exposed.sort(reverse=True)
        _, square, piece_type = exposed[0]
        return (f"The opponent's reply {reply_san} also creates a new attack on your "
                f"{_piece_name(piece_type)} at {chess.square_name(square)}.")
    return None


def _evaluation_loss_sentence(board_before, move, ev):
    """Put a significant engine-score drop into a human-readable scale."""
    best_move = ev.get("best_move")
    if best_move not in board_before.legal_moves or move == best_move:
        return None
    try:
        cp_drop = max(0.0, float(ev.get("best_cp", 0.0)) - float(ev.get("actual_cp", 0.0)))
    except (TypeError, ValueError):
        return None
    if cp_drop < 75.0:
        return None
    best_san = board_before.san(best_move)
    pawns = cp_drop / 100.0
    if cp_drop < 150.0:
        scale = "roughly one pawn"
    elif cp_drop < 300.0:
        scale = f"about {pawns:.1f} pawns"
    else:
        scale = f"around {pawns:.1f} pawns"
    return _variant([
        f"Compared with {best_san}, this gives up {scale} of engine evaluation.",
        f"The gap to {best_san} is significant: the engine score drops by {scale}.",
        f"The engine's preferred {best_san} keeps about {scale} more value in the position.",
    ], board_before, move, "evaluation-gap")


def _pv_san_line(board_before, pv, max_plies=4):
    """Render a short legal principal-variation fragment in SAN notation."""
    if not pv:
        return None
    board = board_before.copy()
    san_moves = []
    for move in list(pv)[:max_plies]:
        if move not in board.legal_moves:
            break
        san_moves.append(board.san(move))
        board.push(move)
    return " ".join(san_moves) if san_moves else None


def explain_move(board_before: chess.Board, move: chess.Move, ev: dict, category: str) -> str:
    """Return an instructive review comment: plan, comparison, and consequence."""
    core = _explain_move_core(board_before, move, ev, category)
    opening_context = _opening_context_sentence(board_before, move, category)
    if move not in board_before.legal_moves:
        return core
    if core.startswith("No reliable explanation"):
        return " ".join(part for part in (opening_context, core) if part)
    # A missed forced mate is already the most important and specific fact in
    # the position. Keep it exact and avoid diluting it with generic advice.
    if core.startswith("Misses a forced mate in "):
        return core

    best_move = ev.get("best_move")
    is_best = best_move == move
    core_lower = core.lower()
    is_generic = any(marker in core_lower for marker in _GENERIC_COMMENT_MARKERS)
    parts = []

    # Name the opening and its plan when the position can be identified.
    if opening_context:
        parts.append(opening_context)

    # Tactical, mating, or material explanations are the most important facts.
    if not is_generic:
        parts.append(core)

    actual_idea = _describe_move_purpose(board_before, move, ev)
    concrete_core_markers = (
        "attacks your", "under attack", "fork", "pin", "check", "wins ",
        "loses ", "sacrifice", "passed pawn", "isolated", "backward pawn",
        "open file", "captures your", "forces mate", "forced mate",
    )
    if actual_idea and (is_generic or not any(token in core_lower for token in concrete_core_markers)):
        parts.append(actual_idea)

    # For an inaccurate move, explain what the engine preferred and what that
    # alternative would accomplish, instead of merely repeating its label.
    if not is_best and best_move in board_before.legal_moves:
        best_idea = _describe_move_purpose(board_before, best_move, ev)
        best_san = board_before.san(best_move)
        if best_idea:
            lowered = best_idea[:1].lower() + best_idea[1:]
            parts.append(f"The stronger alternative was {best_san}: {lowered}")
        else:
            best_line = _pv_san_line(board_before, ev.get("best_pv") or [best_move], max_plies=4)
            if best_line:
                parts.append(f"The engine's preferred continuation begins {best_line}.")

        score_gap = _evaluation_loss_sentence(board_before, move, ev)
        if score_gap and category in ("Inaccuracy", "Mistake", "Blunder", "Miss", "Bad"):
            parts.append(score_gap)

    # Add the opponent's principal reply whenever it reveals a concrete threat,
    # capture, or check. This makes comments less generic without inventing tactics.
    reply_idea = _principal_reply_sentence(board_before, move, ev)
    if reply_idea and (not is_best or len(parts) < 3):
        parts.append(reply_idea)

    # On a strong move, a short PV fragment can show how the plan continues.
    if is_best and len(parts) < 2:
        line = _pv_san_line(board_before, ev.get("best_pv") or [], max_plies=4)
        if line:
            parts.append(f"The main continuation starts {line}.")

    # Remove near-duplicate sentences; the review panel wraps the expanded text.
    unique = []
    seen = set()
    for sentence in parts:
        normalized = " ".join(sentence.lower().split())
        if normalized and not any(
            normalized in previous or previous in normalized for previous in seen
        ):
            seen.add(normalized)
            unique.append(sentence.strip())
    if not unique:
        return core
    return " ".join(unique[:4])
