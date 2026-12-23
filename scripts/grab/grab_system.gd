class_name GrabSystem
extends Node
## Runs hands and grabbables in a fixed order, once per rendered frame (or by step() in tests).

var hands: Array[Hand] = []
var auto := true


func _process(delta: float) -> void:
	if auto:
		step(delta)


func items() -> Array:
	return get_tree().get_nodes_in_group(&"grabbable") if is_inside_tree() else []


func step(dt: float) -> void:
	dt = clampf(dt, 0.0, 0.05)
	if dt <= 0.0:
		return
	var all := items()
	for hand in hands:
		hand.sample(dt)
	for hand in hands:
		_step_hand(hand, all)
	for item: Grabbable in all:
		item.highlight_target = 0.0
	for hand in hands:
		if hand.hover:
			hand.hover.highlight_target = 1.0
	for item: Grabbable in all:
		item.step(dt)
	for hand in hands:
		hand.update_visual(dt)


func _step_hand(hand: Hand, all: Array) -> void:
	if hand.holding and not is_instance_valid(hand.holding):
		hand.holding = null
	hand.hover = null
	var item := hand.holding
	if item:
		if not hand.is_down() or not item.enabled:
			item.end_grab(hand)
		elif hand.tracked and item.break_distance(hand) > Hand.BREAK_DISTANCE:
			item.end_grab(hand)
		return
	if not hand.tracked:
		return
	var target := nearest(hand, all)
	if target == null:
		return
	hand.hover = target
	if hand.press_timer > 0.0:
		hand.press_timer = 0.0
		# Taking something from the other hand swaps it over.
		while target.holders.size() >= target.max_hands:
			target.end_grab(target.holders[0])
		target.begin_grab(hand)
		hand.hover = null


func nearest(hand: Hand, all: Array) -> Grabbable:
	var best: Grabbable = null
	var best_d := INF
	var p := hand.grab_point()
	for item: Grabbable in all:
		if not item.can_grab(hand) or not item.is_visible_in_tree():
			continue
		var d := item.handle_distance(p)
		if d <= item.reach and d < best_d:
			best = item
			best_d = d
	return best


func release_all() -> void:
	for hand in hands:
		if hand.holding:
			hand.holding.end_grab(hand)
		hand.hover = null
