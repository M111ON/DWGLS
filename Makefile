# DWGLS Makefile — 4D Geometry + KIS Timeline
# ═══════════════════════════════════════════════
# Usage:
#   make test          — compile + run all tier-1 tests
#   make test-TIER1    — same as above
#   make test-NAME     — compile + run single test
#   make clean         — remove build artifacts
#   make list          — list available tests

# Ensure mingw gcc is on PATH (MSYS2 bash may not find it by default)
export PATH := /mingw64/bin:$(PATH)

CC      := gcc
CFLAGS  := -O2 -Wall -Wextra -Wno-unused-parameter -Wno-format -I. -Iinclude -Icore -Icore/infra -Icore/infra -no-pie
LDFLAGS := -lm -lws2_32

# ── Auto-discover test sources ────────────────────────
ALL_TESTS := $(patsubst tests/%.c,%,$(wildcard tests/*.c))

# ── Tier 1: self-contained (no missing deps) ──────────
TIER1 := \
  test_shell_gap \
  test_capo_shrink \
  geo_cube_in_dodeca_test \
  kis_4d_explore \
  kis_alternating_verify \
  test_kis_positional_gate \
  test_kis_relocation_gate \
  kis_codec_v6_standalone_test \
  kis_adaptive_deploy \
  kis_container_place \
  section4_seal_residual \
  test_cell_classify \
  test_cube_addr \
  test_cube_container \
  test_cube_in_dodeca \
  test_geo_diamond_map \
  kis_birds_eye \
  kis_multi_container \
  kis_scale_test \
  test_geo_prune \
  test_hex_quad_dual \
  test_hex_quad_dual_upgrades \
  test_geo_inner_field \
  test_planet_detach \
  test_goldberg_frame \
  test_net_walk \
  test_poly11_oracle \
  test_wonder_cube \
  test_planet12 \
  test_saturn_ring \
  test_bfs_planet_watch \
  test_bfs_fold \
  test_gp16_neighbors \
  test_bfs_delete \
  test_bfs_persist_planets \
  test_bfs_migrate \
  test_dual_loop \
  test_geo_fs \
  test_geo_fs_mdim \
  test_geo_fs_generalize \
  test_monitor \
  test_phi_microscope \
  test_lazy_serve_search \
  test_safetensors_reader \
  test_tess_index_frame \
  test_tess_wdim_read \
  test_tess_scale_log \
  test_clim_shift \
  test_concurrent_mdim_read \
  test_tess_frame_seek \
  test_tess_scale_dedup \
  test_tess_scale_log_gear \
  test_tess_gear_full \
  test_ghost_gear_adapter \
  test_tess_magnify \
  test_tess_hex_delta \
  test_tess_sacred \
  test_dodeca_x2 \
  test_walk_sync \
  test_walk_bench \
  test_parity_sector \
  test_cache_locality \
  test_tess_subdivide \
  test_tess_scale_wire \
  test_tess_tetra_axis \
  test_tess_torus \
  test_tess_tetra_torus \
  test_tess_12x1728 \
  test_geo_sync_bridge \
  test_tess_geo_jump_walks \
  test_tess_full_cycle \
  test_tess_belt \
  test_tess_tensor_belt \
  test_tess_ghost \
  test_tess_leverage \
  test_tess_registry_gate \
  test_tess_trace \
  test_tess_wiring \
  test_v5_collision \
  test_gguf_box \
  test_gguf_window_chain \
  test_gguf_real_gate \
  test_gguf_multi_model \
  test_bfs_persist \
  test_bfs_stability \
  test_geo_bfs_hub \
  test_bfs_seek_anchor \
  test_bfs_breath \
  twin_seeker_test \
  twin_seeker_hard_test \
  test_6ico_tesseract \
  test_18tes_field \
  test_moe_expert \
  test_6ico_integration \
  test_hyper_delta_format \
  test_residual_space \
  test_ghost_lift \
  test_ghost_envelope \
  test_cap_account \
  test_cap_tune_real \
  test_cap_tune_safetensors \
  test_cap_tune_fs \
  test_cap_chain_roundtrip \
  test_cap_chain_big \
  test_rs_persist \
  test_cap_scheme \
  test_breathing_fs \
  test_shell \
  test_tess_header \
  test_geofs \
  test_fibo_checkpoint \
  test_fibo_walk \
  test_fibo_dual_rail \
  test_geo_hyperbolic \
  test_geo_hyper_fs \
  test_geo_hyper_real \
  test_rdh_addr \
  test_scale_bridge \
  test_iso_rot90 \
  test_iso_fold \
  test_kis_cube_views \
  test_tied_dedup \
  test_goldberg_decagram \
  test_goldberg_store \
  test_goldberg_file \
  test_goldberg_lazy \
  test_ggf_walk \
  test_goldberg_mmap \
  test_ggf_walk_mmap \
  test_ggf_ckpt_replay \
  test_ggf_fs \
  test_geo_dual_view \
  test_geo_lblock \
  test_wang_tantrix \
  test_hyp_fusion \
  test_hyp_fusion_e2e \
  test_ghost_direct \
  test_pair_table \
  test_hybrid_kv \
  test_kv_remap \
  test_kv_remap_diamond \
  test_kv_geofs_bridge \
  test_kv_rail_geofs \
  test_kv_dramtile \
  test_gear_wire_bridge \
  test_tess_stream \
  test_tess_moe_bridge \
  test_tesspack \
  test_26cell \
  test_dim_bridge \
  test_shifts \
  test_loshu \
  test_gpu_pipeline \
  test_gpu_small_batch \
  test_jet_phase_align \
  test_jet_select_prod \
  test_jet_coalesce_bench \
  test_d4_linesum_bridge \
  test_twin_rebalance \
  test_triality_serve \
  test_lblock_bridge \
  test_rr_gate \
    test_fractal_addr \
    test_entropy_quadtree \
  test_window_ladder \
  test_b_fs_base \
  test_b_fs_dim \
  test_b_fs_kv \
  test_b_fs_ann \
  test_spatial_locality \
  test_bfs_hnsw \
  test_bcr \
  test_bcr_mm

# ── เทสต์ที่เหลือ (ไม่ได้อยู่ใน TIER1/TIER2) = legacy ประวัติการพัฒนา ──
# เขียนก่อน rescope 2026-08-14 — เก็บไว้ย้อนดูเท่านั้น ไม่ใช้ยืนยันระบบปัจจุบัน
# รายละเอียด: docs/LEGACY_TESTS.md

# ── Tier 2: need gguf_reader.h or geo_frame_seek.h ────
# (removed: kis_codec_v5_test, kis_codec_v6_test, kis_map_roundtrip,
#  kis_real_gguf_test, test_geo_sid_verify, test_rail_hub,
#  test_qwen3_microscope, test_real_gguf_microscope, test_geo_inference,
#  test_geo_sid_loader — cross-repo deps, hang on fail)
TIER2 := \
  kis_codec_v4_test \
  test_geo_tensor_hub \
  test_geo_zerocopy \
  test_geo_rail_hub

# ── Tier 2 include dir (gguf_reader.h moved here) ────
TIER2_CFLAGS := $(CFLAGS) -Icore

# ── Test Groups (agent workflow: smoke → group → full) ──
# Usage: make test-smoke        (fast sanity, ~15 tests)
#        make test-kis          (KIS subsystem only)
#        make test-<group>      (any group below)
#        make test              (full TIER1+TIER2)
#
# Workflow: start=session→smoke, edit→relevant group, end→full test

# SMOKE: 1 fastest test per subsystem — covers everything in <10s
SMOKE :=   kis_codec_v6_standalone_test   test_tess_index_frame   test_geo_fs   test_gguf_box   test_bfs_persist   test_cap_account   test_ghost_gear_adapter   test_cube_addr   test_fibo_walk   test_goldberg_decagram   test_hyp_fusion   test_kv_remap   test_scale_bridge   test_scale_meet   test_tesspack   test_6ico_tesseract

# KIS: codec + timeline + container
KIS :=   kis_4d_explore   kis_alternating_verify   kis_codec_v6_standalone_test   kis_adaptive_deploy   kis_container_place   kis_birds_eye   kis_multi_container   kis_scale_test   test_v5_collision   test_kis_cube_views

# TESS: tessellation pipeline (biggest group)
TESS :=   test_bub   test_tess_index_frame   test_tess_wdim_read   test_tess_scale_log   test_tess_frame_seek   test_tess_scale_dedup   test_tess_scale_log_gear   test_tess_gear_full   test_tess_magnify   test_tess_hex_delta   test_tess_sacred   test_tess_subdivide   test_tess_scale_wire   test_tess_tetra_axis   test_tess_torus   test_tess_tetra_torus   test_tess_12x1728   test_tess_geo_jump_walks   test_tess_full_cycle   test_tess_belt   test_tess_tensor_belt   test_tess_ghost   test_tess_leverage   test_tess_registry_gate   test_tess_trace   test_tess_wiring   test_tess_header   test_tess_stream   test_tess_moe_bridge   test_scatter_single   test_tess_view   test_tesspack_tiles

# GEO: geometry core + address space + hyperbolic
# GEO_FAST: <0.5s each — run often
GEO_FAST :=   geo_cube_in_dodeca_test   test_cell_classify   test_cube_addr   test_cube_container   test_cube_in_dodeca   test_geo_diamond_map   test_geo_prune   test_geo_fs   test_geo_fs_generalize   test_dodeca_x2   test_geo_sync_bridge   test_geo_hyperbolic   test_geo_hyper_fs   test_geo_hyper_real   test_geo_dual_view   test_geo_lblock   test_octa_frame   test_lblock3d   test_moore   test_wang_tantrix   test_goldberg_decagram   test_goldberg_store   test_goldberg_file   test_goldberg_lazy   test_hex_quad_dual   test_hex_quad_dual_upgrades   test_geo_inner_field   test_planet_detach   test_goldberg_frame   test_net_walk   test_wonder_cube   test_planet12   test_gp16_neighbors   test_dual_loop   test_poly11_oracle   test_kineticfan_field   test_clim_record   test_mv_node   test_mm_route   test_mm_wang   test_mm_wang6   test_lblock6   test_frustum_trit   test_frustum_slot64   test_frustum_route   test_frustum_memory_adapter   test_frustum_memory_resolve   test_gguf_frustum_direct   test_gguf_frustum_pointer   test_bfs_tensor_pipeline   test_bfs_gguf_frustum   test_voronoi_mask   test_tower_ladder   test_chain_compile   test_ghost_haunt   test_id_route_log   test_anchor_metatron   test_anchor_metatron_addr \
	test_id_feedback \
	test_id_contract \
	test_p5_value_gate \
	test_light_index \
	test_wang_gate \
	test_frustum_descent \
	test_kv_fault \
	test_addr_orbit \
	test_wang_latch \
	test_branch_isolation \
	test_ring_compat \
	test_serve_window \
	test_beam_addressing \
	test_deterministic \
	test_lettercube
# GEO_SLOW: >1s each — run before commit only
GEO_SLOW :=   test_geo_bfs_hub   test_geo_fs_mdim   test_goldberg_mmap
# GEO: full set
GEO := $(GEO_FAST) $(GEO_SLOW)

# ACTIVE: daily dev — hex-quad-dual + codec + tess core (~40 tests, <15s)
ACTIVE := \
  $(GEO_FAST) \
  kis_codec_v6_standalone_test   kis_4d_explore   kis_alternating_verify \
  test_tess_index_frame   test_tess_frame_seek   test_tess_scale_log \
  test_tess_gear_full   test_tess_hex_delta   test_tess_magnify \
  test_tess_sacred   test_tess_subdivide   test_tess_scale_wire \
  test_tess_full_cycle   test_tess_header   test_tess_stream \
  test_hex_quad_dual   test_twin_rebalance   test_d4_linesum_bridge

# GGUF: model loading + box routing
GGUF :=   test_gguf_box   test_gguf_window_chain   test_gguf_real_gate   test_gguf_multi_model   test_safetensors_reader   test_ggf_walk   test_ggf_walk_mmap   test_ggf_ckpt_replay   test_ggf_fs   test_planet_real   test_hyper_jump_real   test_hyper_seeker_real   test_hyper_resolve   test_hyper_request   test_vol6_hj_real   test_anchor_tess

# BFS: breathing filesystem + seek
BFS :=   test_bfs_persist   test_bfs_stability   test_bfs_seek_anchor   test_bfs_breath   test_breathing_fs   test_geo_hyper_fs   test_geo_hyper_real   test_bfs_planet_watch   test_bfs_fold   test_bfs_delete   test_bfs_persist_planets   test_bfs_migrate   test_bfs_quadtree   test_bfs_wangate   test_bfs_evict   test_bfs_residency

# CAP: capacity/accounting + chain
CAP :=   test_cap_account   test_cap_tune_real   test_cap_tune_safetensors   test_cap_tune_fs   test_cap_chain_roundtrip   test_cap_chain_big   test_cap_scheme

# GHOST: ghost lift + envelope + direct
GHOST :=   test_ghost_gear_adapter   test_ghost_lift   test_ghost_envelope   test_ghost_direct

# KV: remap + hybrid + rail bridge
KV :=   test_kv_remap   test_kv_remap_diamond   test_kv_geofs_bridge   test_kv_rail_geofs   test_kv_dramtile   test_hybrid_kv   test_anchor_route   test_anchor_routed   test_anchor_determinism   test_mdim_save_atomic   test_anchor_route_topb   test_anchor_save_atomic   kv_temporal_test   test_kv_lease   test_anchor_route_witness

# 6ICO: compound field + MoE
SIXICO :=   test_6ico_tesseract   test_18tes_field   test_moe_expert   test_6ico_integration   test_moe_jet

# FIBO: fibonacci walk + dual rail
FIBO :=   test_fibo_checkpoint   test_fibo_walk   test_fibo_dual_rail

# WALK: walk/bench/parity/cache
WALK :=   test_walk_sync   test_walk_bench   test_parity_sector   test_cache_locality   test_hyper_jump   test_occlusion_residual   test_gidpith_gates   test_gidpith_weave   test_hyper_conserve   test_hj_gj_unify   test_hyper_seeker   test_hyper_scale   test_vol6   test_vol6_res   test_vol6_stripe   test_vol6_spill   test_vol6_viewport

# ── Group runner (generic) ────────────────────────────
# Usage: make test-group GROUP="kis tess geo"
define run_group
	@pass=0; fail=0; skipped=0; \
	for t in $(1); do \
	  if [ -f tests/$$t.c ]; then \
	    if [ ! -f $(BUILD)/test-$$t ] || [ tests/$$t.c -nt $(BUILD)/test-$$t ] || [ -n "$$(find core -newer $(BUILD)/test-$$t -name '*.h' 2>/dev/null | head -1)" ]; then \
	      $(CC) $(CFLAGS) -o $(BUILD)/test-$$t tests/$$t.c $(LDFLAGS) 2>/dev/null || true; \
	    fi; \
	    if ./$(BUILD)/test-$$t >/dev/null 2>&1; then \
	      echo "  ✅ $$t"; pass=$$((pass+1)); \
	    else \
	      echo "  ❌ $$t (RUN FAIL)"; fail=$$((fail+1)); \
	    fi; \
	  else \
	    echo "  ⚠️  $$t (NOT FOUND, skipped)"; skipped=$$((skipped+1)); \
	  fi; \
	done; \
	echo "───────────────────────────────────────"; \
	echo "PASS: $$pass  FAIL: $$fail  SKIP: $$skipped"
endef
# ── Individual group targets ──────────────────────────
MODEL ?= F:/model/Qwen3-Embedding-0.6B-Q8_0.gguf
MIB   ?= 256

.PHONY: tower-ladder-real
tower-ladder-real: tools/tower_ladder_real.c core/geo_tower_ladder.h | $(BUILD)
	@echo "▶ BUILD  tower_ladder_real (real GGUF byte exercise, 4 views)"
	$(CC) $(CFLAGS) -o $(BUILD)/tower_ladder_real tools/tower_ladder_real.c $(LDFLAGS)
	@echo "══ TOWER LADDER — real GGUF byte exercise ══"
	@./$(BUILD)/tower_ladder_real.exe $(MODEL) $(MIB)

# ── Tensor proof (2026-12-06): receipts in docs/TENSOR-PROOF-2026-12-06.md ──
TESSPACK_PROOF ?= I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack
.PHONY: tensor-multireader haunt-swap reshape-pack demand-tensor
tensor-multireader: tools/tensor_multireader_bench.c | $(BUILD)
	@echo "▶ BUILD  tensor_multireader_bench (N readers: disjoint vs shared/cache)"
	$(CC) $(CFLAGS) -o $(BUILD)/tensor_multireader_bench tools/tensor_multireader_bench.c $(LDFLAGS)
	@./$(BUILD)/tensor_multireader_bench.exe "$(TESSPACK_PROOF)" --mb 256 --reps 4 --disjoint
haunt-swap: tests/test_haunt_swap.c core/geo_tess_window.h core/geo_tess_container.h | $(BUILD)
	@echo "▶ BUILD  test_haunt_swap (Haunt: 1 active + N dormant shadows)"
	$(CC) $(CFLAGS) -o $(BUILD)/test_haunt_swap tests/test_haunt_swap.c $(LDFLAGS)
	@./$(BUILD)/test_haunt_swap.exe "$(TESSPACK_PROOF)" 8
reshape-pack: tests/test_reshape_pack.c core/multi_view_container.h | $(BUILD)
	@echo "▶ BUILD  test_reshape_pack (reshape = view switch, no repack)"
	$(CC) $(CFLAGS) -o $(BUILD)/test_reshape_pack tests/test_reshape_pack.c $(LDFLAGS)
	@./$(BUILD)/test_reshape_pack.exe "$(TESSPACK_PROOF)" 200
demand-tensor: tests/test_demand_tensor.c core/breathe_commit.h | $(BUILD)
	@echo "▶ BUILD  test_demand_tensor (frame-granular handoff: demand-filled pages)"
	$(CC) $(CFLAGS) -o $(BUILD)/test_demand_tensor tests/test_demand_tensor.c $(LDFLAGS)
	@./$(BUILD)/test_demand_tensor.exe "$(TESSPACK_PROOF)"

.PHONY: test-smoke test-active test-kis test-tess test-geo test-gguf test-bfs test-cap test-ghost test-kv test-6ico test-fibo test-walk

test-smoke: | $(BUILD)
	@echo "══ SMOKE TEST (fast sanity) ══"
	$(call run_group,$(SMOKE))

test-active: | $(BUILD)
	@echo "══ ACTIVE (daily dev: hex-quad-dual + codec + tess) ══"
	$(call run_group,$(ACTIVE))

test-kis: | $(BUILD)
	@echo "══ KIS (codec + timeline) ══"
	$(call run_group,$(KIS))

test-tess: | $(BUILD)
	@echo "══ TESS (tessellation pipeline) ══"
	$(call run_group,$(TESS))

test-geo: | $(BUILD)
	@echo "══ GEO (geometry core + hyperbolic) ══"
	$(call run_group,$(GEO))

test-geo-fast: | $(BUILD)
	@echo "══ GEO FAST (<0.5s each) ══"
	$(call run_group,$(GEO_FAST))

test-geo-slow: | $(BUILD)
	@echo "══ GEO SLOW (>1s each, pre-commit only) ══"
	$(call run_group,$(GEO_SLOW))

test-gguf: | $(BUILD)
	@echo "══ GGUF (model loading + box routing) ══"
	$(call run_group,$(GGUF))

test-bfs: | $(BUILD)
	@echo "══ BFS (breathing filesystem) ══"
	$(call run_group,$(BFS))

test-cap: | $(BUILD)
	@echo "══ CAP (capacity/accounting) ══"
	$(call run_group,$(CAP))

test-ghost: | $(BUILD)
	@echo "══ GHOST (ghost lift + envelope) ══"
	$(call run_group,$(GHOST))

test-kv: | $(BUILD)
	@echo "══ KV (remap + hybrid + rail) ══"
	$(call run_group,$(KV))

test-6ico: | $(BUILD)
	@echo "══ 6ICO (compound field + MoE) ══"
	$(call run_group,$(SIXICO))

test-fibo: | $(BUILD)
	@echo "══ FIBO (fibonacci walk) ══"
	$(call run_group,$(FIBO))

test-walk: | $(BUILD)
	@echo "══ WALK (walk/bench/parity) ══"
	$(call run_group,$(WALK))

# ── Multi-group: make test-groups GROUPS="kis tess" ───
test-groups: | $(BUILD)
	@for g in $(GROUPS); do 	  $(MAKE) test-$$g; 	done

# ── Build targets ─────────────────────────────────────
BUILD := build

.PHONY: all test clean list tier1 tier2 help test-smoke test-kis test-tess test-geo test-geo-fast test-geo-slow test-gguf test-bfs test-cap test-ghost test-kv test-6ico test-fibo test-walk test-groups contract contract-strict contract-test

all: test

# ── CONTRACT FENCE ─────────────────────────────────────
# Headers declare constraints in prose ("No malloc", "No float").
# Nothing checked them. This does. Violations warn by default;
# --strict makes them a hard failure for CI / pre-commit.
contract:
	@python3.11 tools/contract_fence.py --dir core

contract-strict:
	@python3.11 tools/contract_fence.py --dir core --strict

contract-test:
	@echo "══ CONTRACT FENCE self-test ══"
	@python3.11 tools/test_contract_fence.py

# ── Single test ───────────────────────────────────────
# Saturn ring uses CUDA (GPU 1 VRAM) — needs cuda include/lib
test-saturn_ring: tests/test_saturn_ring.c | $(BUILD)
	@echo "▶ BUILD  $< (cuda)"
	$(CC) $(CFLAGS) -I/i/cuda_temp/include -o $(BUILD)/$@ $< $(LDFLAGS) -L/i/cuda_temp/lib/x64 -lcudart
	@echo "▶ RUN    $@"
	@./$(BUILD)/$@ && echo "✅ $@ PASS" || echo "❌ $@ FAIL"

test-%: tests/%.c | $(BUILD)
	@echo "▶ BUILD  $<"
	$(CC) $(CFLAGS) -o $(BUILD)/$@ $< $(LDFLAGS)
	@echo "▶ RUN    $@"
	@./$(BUILD)/$@ && echo "✅ $@ PASS" || echo "❌ $@ FAIL"

# ── Run all tier-1 tests ──────────────────────────────
test: tier1 tier2
	@echo "═══════════════════════════════════════"
	@echo "TIER1: $(words $(TIER1)) tests"
	@echo "TIER2: $(words $(TIER2)) tests"
	@echo "═══════════════════════════════════════"

tier1: | $(BUILD)
	@pass=0; fail=0; \
	for t in $(TIER1); do \
	  if [ -f tests/$$t.c ]; then \
	    if [ ! -f $(BUILD)/test-$$t ] || [ tests/$$t.c -nt $(BUILD)/test-$$t ] || [ -n "$$(find core -newer $(BUILD)/test-$$t -name '*.h' 2>/dev/null | head -1)" ]; then \
	      $(CC) $(CFLAGS) -o $(BUILD)/test-$$t tests/$$t.c $(LDFLAGS) 2>/dev/null || true; \
	    fi; \
	    if ./$(BUILD)/test-$$t >/dev/null 2>&1; then \
	      echo "  ✅ $$t"; pass=$$((pass+1)); \
	    else \
	      echo "  ❌ $$t (RUN FAIL)"; fail=$$((fail+1)); \
	    fi; \
	  fi; \
	done; \
	echo "───────────────────────────────────────"; \
	echo "PASS: $$pass / $$((pass+fail))  FAIL: $$fail"

tier2: | $(BUILD)
	@pass=0; fail=0; \
	for t in $(TIER2); do \
	  if [ -f tests/$$t.c ]; then \
	    if [ ! -f $(BUILD)/test-$$t ] || [ tests/$$t.c -nt $(BUILD)/test-$$t ] || [ -n "$$(find core -newer $(BUILD)/test-$$t -name '*.h' 2>/dev/null | head -1)" ]; then \
	      $(CC) $(TIER2_CFLAGS) -o $(BUILD)/test-$$t tests/$$t.c $(LDFLAGS) 2>/dev/null || true; \
	    fi; \
	    if ./$(BUILD)/test-$$t >/dev/null 2>&1; then \
	      echo "  ✅ $$t"; pass=$$((pass+1)); \
	    else \
	      echo "  ❌ $$t (RUN FAIL)"; fail=$$((fail+1)); \
	    fi; \
	  fi; \
	done; \
	echo "───────────────────────────────────────"; \
	echo "TIER2 — PASS: $$pass / $$((pass+fail))  FAIL: $$fail"

# ── CLI binaries ─────────────────────────────────────
MDIM_CLI_BIN := $(BUILD)/mdim_cli

mdim_cli: tools/mdim_cli.c core/geofs_mdim.h | $(BUILD)
	@echo "▶ BUILD  mdim_cli"
	$(CC) $(CFLAGS) -o $(MDIM_CLI_BIN) tools/mdim_cli.c $(LDFLAGS)
	@echo "✅ mdim_cli ready → ./$(MDIM_CLI_BIN) help"

bench_mdim_timeline: tools/bench_mdim_timeline.c core/geofs_mdim.h | $(BUILD)
	@echo "▶ BUILD  bench_mdim_timeline"
	$(CC) $(CFLAGS) -o $(BUILD)/bench_mdim_timeline tools/bench_mdim_timeline.c $(LDFLAGS)
	@echo "✅ bench ready → ./$(BUILD)/bench_mdim_timeline"

bench_mdim_fs: bench/fs_bench_mdim.c core/geofs_mdim.h | $(BUILD)
	@echo "▶ BUILD  bench_mdim_fs"
	$(CC) $(CFLAGS) -o $(BUILD)/fs_bench_mdim bench/fs_bench_mdim.c $(LDFLAGS)
	@echo "✅ bench ready → ./$(BUILD)/fs_bench_mdim [n_files] [file_bytes]"

# ── Streaming chain scan (whole folder — manual, not TIER1) ──
cap_scan: tools/cap_chain_scan.c core/geo_cap_account.h core/geo_ghost_lift.h | $(BUILD)
	@echo "▶ BUILD  cap_chain_scan"
	$(CC) $(CFLAGS) -o $(BUILD)/cap_chain_scan tools/cap_chain_scan.c $(LDFLAGS)
	@echo "✅ cap_scan ready → ./$(BUILD)/cap_chain_scan [root] (default F:/notebookLM)"

# ── Pair-table lazy refresh cost (write-heavy stream — manual) ──
pair_scan: tools/pair_refresh_scan.c core/geo_cap_account.h core/geo_ghost_lift.h | $(BUILD)
	@echo "▶ BUILD  pair_refresh_scan"
	$(CC) $(CFLAGS) -o $(BUILD)/pair_refresh_scan tools/pair_refresh_scan.c $(LDFLAGS)
	@echo "✅ pair_scan ready → ./$(BUILD)/pair_refresh_scan [root] [batch] [max_files]"

# ── Adaptive scheme decision (per-file vs global — manual) ──
cap_scheme: tools/cap_scheme_choose.c core/geo_placement_choose.h | $(BUILD)
	@echo "▶ BUILD  cap_scheme_choose"
	$(CC) $(CFLAGS) -o $(BUILD)/cap_scheme_choose tools/cap_scheme_choose.c $(LDFLAGS)
	@echo "✅ cap_scheme ready → ./$(BUILD)/cap_scheme_choose [root]"

# ── Silk-screen feasibility (unique maps under rotation+reversal — manual) ──
silk_scan: tools/silk_screen_scan.c core/gguf_box.h | $(BUILD)
	@echo "▶ BUILD  silk_screen_scan"
	$(CC) $(CFLAGS) -o $(BUILD)/silk_screen_scan tools/silk_screen_scan.c $(LDFLAGS)
	@echo "✅ silk_scan ready → ./$(BUILD)/silk_screen_scan [model.gguf ...]"

# ── Two-gap fill probe (deterministic transform + residual — manual) ──
two_gap_fill: tools/two_gap_fill.c | $(BUILD)
	@echo "▶ BUILD  two_gap_fill"
	$(CC) $(CFLAGS) -o $(BUILD)/two_gap_fill tools/two_gap_fill.c $(LDFLAGS)
	@echo "✅ two_gap_fill ready → ./$(BUILD)/two_gap_fill [wav]"

# ── T1.1 normal/bump/displacement map probe (manual) ──
normal_map: tools/normal_map_probe.c core/gguf_reader.h | $(BUILD)
	@echo "▶ BUILD  normal_map_probe"
	$(CC) $(CFLAGS) -o $(BUILD)/normal_map_probe tools/normal_map_probe.c $(LDFLAGS)
	@echo "✅ normal_map ready → ./$(BUILD)/normal_map_probe --syn smooth|sine2d|noise <n> | --file <path> <cols> | --gguf <model> <tensor_idx>"

# ── Hosoya fibo grid × geo_seed 12-coset (SVG decode + coupling — manual) ──
hosoya_seed: tools/hosoya_seed_probe.c core/geo_seed.h | $(BUILD)
	@echo "▶ BUILD  hosoya_seed_probe"
	$(CC) $(CFLAGS) -o $(BUILD)/hosoya_seed_probe tools/hosoya_seed_probe.c $(LDFLAGS)
	@echo "✅ hosoya_seed ready → ./$(BUILD)/hosoya_seed_probe"

# ── b-bond: direct resolve vs scan — chunk ไม่ต้องรันเลข (manual) ──
bond_direct: tools/bond_direct_resolve.c | $(BUILD)
	@echo "▶ BUILD  bond_direct_resolve"
	$(CC) $(CFLAGS) -o $(BUILD)/bond_direct_resolve tools/bond_direct_resolve.c $(LDFLAGS)
	@echo "✅ bond_direct ready → ./$(BUILD)/bond_direct_resolve"

# ── Bond จาก tetris: a[1]b[2]b[3]a — external/private semantics (manual) ──
bond_tetris: tools/bond_tetris_probe.c | $(BUILD)
	@echo "▶ BUILD  bond_tetris_probe"
	$(CC) $(CFLAGS) -o $(BUILD)/bond_tetris_probe tools/bond_tetris_probe.c $(LDFLAGS)
	@echo "✅ bond_tetris ready → ./$(BUILD)/bond_tetris_probe"

# ── Candidate → hyperbolic role map (20736 = 3 axes × 2 cylinders — manual) ──
hyp_candidate_map: tools/hyp_candidate_map.c | $(BUILD)
	@echo "▶ BUILD  hyp_candidate_map"
	$(CC) $(CFLAGS) -o $(BUILD)/hyp_candidate_map tools/hyp_candidate_map.c $(LDFLAGS)
	@echo "✅ hyp_candidate_map ready → ./$(BUILD)/hyp_candidate_map"

# ── Cube-look vs Cylinder-manage probe (20736 = 18×8×144 = 6×3456 — manual) ──
cube_cylinder: tools/cube_cylinder_probe.c | $(BUILD)
	@echo "▶ BUILD  cube_cylinder_probe"
	$(CC) $(CFLAGS) -o $(BUILD)/cube_cylinder_probe tools/cube_cylinder_probe.c $(LDFLAGS)
	@echo "✅ cube_cylinder ready → ./$(BUILD)/cube_cylinder_probe"

# ── RDH vs FNV-1a micro-benchmark (rdtsc cycle-accurate — manual) ──
rdh_bench: tools/rdh_bench.c core/geo_rdh_addr.h core/gguf_box.h | $(BUILD)
	@echo "▶ BUILD  rdh_bench"
	$(CC) $(CFLAGS) -o $(BUILD)/rdh_bench tools/rdh_bench.c $(LDFLAGS)
	@echo "✅ rdh_bench ready → ./$(BUILD)/rdh_bench [model.gguf ...]"

# ── BAKE-1: RDH walk over a real GGUF (report only, writes nothing) ──
# Gate models per docs/BAKE-PLAN-2026-12-07.md §4 B1.
BAKE_SCAN_MODELS ?= I:/model/Qwen3-0.6B-Q8_0.gguf I:/model/Qwen2.5-0.5B-Instruct-Q8_0.gguf
bake-rdh-scan: tools/bake_rdh_scan.c core/rdh_addr.h core/rdh_capture.h core/gguf_reader.h | $(BUILD)
	@echo "▶ BUILD  bake_rdh_scan (RDH walk, report only)"
	$(CC) $(CFLAGS) -o $(BUILD)/bake_rdh_scan tools/bake_rdh_scan.c $(LDFLAGS)
	@for m in $(BAKE_SCAN_MODELS); do \
	  test -f "$$m" || { echo "  (skip: $$m not found)"; continue; }; \
	  ./$(BUILD)/bake_rdh_scan.exe "$$m" || echo "  (scan exit=$$?)"; \
	done

# ── Fibo clock checkpoint-replay sweep (custom table/field/dist/volume/pattern) ──
# --sweep เขียน image+manifest ลง build/ckpt + verify จากดิสก์ใน fresh process ทุก config
# --verify-all [DIR] ตรวจใหม่ทีหลัง · --economy X.X ปรับ threshold verdict
fibo_sweep: tools/fibo_checkpoint_sweep.c core/geo_ghost_lift.h core/infra/fibo_spine.h core/fibo_walk.h | $(BUILD)
	@echo "▶ BUILD  fibo_checkpoint_sweep"
	$(CC) $(CFLAGS) -o $(BUILD)/fibo_checkpoint_sweep tools/fibo_checkpoint_sweep.c $(LDFLAGS)
	@echo "✅ fibo_sweep ready → ./$(BUILD)/fibo_checkpoint_sweep [--sweep|key=value ...|--verify-all|--verify-img=IMG,CFG]"

# ── 3-way speed comparison: MAP(geometric) vs Classic file I/O vs RAM floor ──
# MAP  = dram_addr -> mmap offset (coordinate = address, no hash)
# Classic = contiguous file + index (traditional FS floor)
# RAM  = heap memcpy (physical ceiling)
geo_bench: tools/geo_speed_bench.c core/infra/geo_dram_tile.h | $(BUILD)
	@echo "▶ BUILD  geo_speed_bench"
	$(CC) $(CFLAGS) -o $(BUILD)/geo_speed_bench tools/geo_speed_bench.c $(LDFLAGS)
	@echo "✅ geo_speed_bench ready → ./$(BUILD)/geo_speed_bench"

geo_kv_bench: tools/geo_kv_real_bench.c core/gguf_reader.h core/infra/geo_dram_tile.h | $(BUILD)
	@echo "▶ BUILD  geo_kv_real_bench"
	$(CC) $(CFLAGS) -o $(BUILD)/geo_kv_real_bench tools/geo_kv_real_bench.c $(LDFLAGS)
	@echo "✅ geo_kv_real_bench ready → ./$(BUILD)/geo_kv_real_bench <model.gguf>"

gguf_hybrid_bench: tools/gguf_hybrid_bench.c core/gguf_reader.h | $(BUILD)
	@echo "▶ BUILD  gguf_hybrid_bench"
	$(CC) $(CFLAGS) -o $(BUILD)/gguf_hybrid_bench tools/gguf_hybrid_bench.c $(LDFLAGS)
	@echo "✅ gguf_hybrid_bench ready → ./$(BUILD)/gguf_hybrid_bench <model.gguf>"
tess_window_bench: tools/tess_window_bench.c core/geo_tess_container.h core/geo_tess_window.h core/geo_tesseract_addr.h | $(BUILD)
	@echo "▶ BUILD  tess_window_bench"
	$(CC) $(CFLAGS) -o $(BUILD)/tess_window_bench tools/tess_window_bench.c $(LDFLAGS)
	@echo "✅ tess_window_bench ready → ./$(BUILD)/tess_window_bench <pack.tesspack> [--mb N]"

# ── Housekeeping ──────────────────────────────────────
$(BUILD):
	mkdir -p $(BUILD)

clean:
	rm -rf $(BUILD)

# ── Batch converter (cross-repo: DWGLS + FGLS_new) ────
BATCH_SRC := tools/geo_batch_convert.c
BATCH_BIN := $(BUILD)/geo_batch_convert.exe
BATCH_CFLAGS := $(CFLAGS) -I I:/FGLS_new/runner

batch: $(BATCH_SRC) | $(BUILD)
	@echo "▶ BUILD  batch converter"
	$(CC) $(BATCH_CFLAGS) -o $(BATCH_BIN) $(BATCH_SRC) $(LDFLAGS)
	@echo "✅ geo_batch_convert.exe ready"

# ── Run batch: make batch-run GGUF=I:/model/file.gguf DIR=./output
batch-run: batch
	@$(BATCH_BIN) $(GGUF) $(DIR)

list:
	@echo "All tests ($(words $(ALL_TESTS))):"
	@for t in $(ALL_TESTS); do echo "  $$t"; done
	@echo ""
	@echo "Tier 1 (self-contained): $(words $(TIER1))"
	@echo "Tier 2 (need gguf_reader): $(words $(TIER2))"

help:
	@echo "make test           — compile + run ALL tests (TIER1+TIER2)"
	@echo "make test-smoke     — fast sanity (~15 tests, <10s)"
	@echo "make test-NAME      — run single test"
	@echo ""
	@echo "Groups: kis tess geo gguf bfs cap ghost kv 6ico fibo walk"
	@echo "  make test-kis      — KIS subsystem only"
	@echo "  make test-tess     — tessellation pipeline"
	@echo "  make test-groups GROUPS="kis tess" — multi-group"
	@echo ""
	@echo "Contract fence:"
	@echo "  make contract        — headers vs their own declared constraints"
	@echo "  make contract-strict — same, exits 1 on violation (CI/pre-commit)"
	@echo "  make contract-test   — self-test of the fence itself"
	@echo ""
	@echo "Workflow: smoke→edit→group→full"
	@echo "make clean          — remove build/"
	@echo "make list           — list all tests"

# ── GeoFS MDIM CLI ───────────────────────────────────────
mdim: $(BUILD)/mdim_cli

$(BUILD)/mdim_cli: tools/mdim_cli.c core/geofs_mdim.h | $(BUILD)
	$(CC) $(CFLAGS) -o $(BUILD)/mdim_cli tools/mdim_cli.c $(LDFLAGS)
	@echo "✅ mdim_cli ready — create/summon/get/list/info/view/history/unsummon"

# ── Tier 3: llama.cpp graft (step ③) — needs I:/llama + Qwen GGUF ──
LLAMA_INC = I:/llama/include
LLAMA_DLL = I:/llama/llama-v040-bin-win-vulkan-x64
LLAMA_GGUF ?= I:/model/Qwen2.5-0.5B-Instruct-Q8_0.gguf
MOE_GGUF   ?= F:/model/qwen3-4b-moe-q4_k_m.gguf
MOE_TESSPACK ?= F:/model/qwen3moe.tesspack

# Cactus graft: assemble graft GGUF from gguf_box (header scion + zero-copy
# body from the source mmap), load it with real llama.cpp, compare inference
# logits bitwise with the original file, and prove reroute-link routing.
graft-llama:
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	@mkdir -p build
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o build/test_gguf_graft_llama tests/test_gguf_graft_llama.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	PATH="$(LLAMA_DLL):$$PATH" ./build/test_gguf_graft_llama $(LLAMA_GGUF) $(LLAMA_DLL)

# HJ inference proof: model bytes live hj-scattered (hj3 144-blocks), the
# callback gathers each tensor back and serves it; logits+40 tokens must
# match the direct-load baseline bitwise. Needs the patched build_zc2 DLLs
# (stock v040 rejects callback pointers: "no host buffer for Vulkan_Host").
ZC2_DIR = I:/llama/llama.cpp/build_zc2/bin/Release
ZC2_INC = I:/llama/llama.cpp/include
ZC2_GGML_INC = I:/llama/llama.cpp/ggml/include
moe-stream-proof: | $(BUILD)
	@test -f $(ZC2_DIR)/llama.dll || { echo "  (skip: zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I $(ZC2_INC) -I $(ZC2_GGML_INC) -o $(BUILD)/moe_stream_proof tools/moe_stream_proof.c \
	    $(ZC2_DIR)/llama.dll $(ZC2_DIR)/ggml.dll $(ZC2_DIR)/ggml-base.dll \
	    $(ZC2_DIR)/ggml-cpu-x64.dll -lpsapi -lm
hj-infer: | $(BUILD)
	@test -f $(ZC2_DIR)/llama.dll || { echo "  (skip: zc2 DLLs not found)"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I $(ZC2_INC) -I $(ZC2_GGML_INC) -o $(BUILD)/hj_infer_proof tools/hj_infer_proof.c \
	    $(ZC2_DIR)/llama.dll $(ZC2_DIR)/ggml.dll $(ZC2_DIR)/ggml-base.dll \
	    $(ZC2_DIR)/ggml-cpu-x64.dll -lm
	PATH="$(ZC2_DIR):$$PATH" ./$(BUILD)/hj_infer_proof $(LLAMA_GGUF) $(ZC2_DIR)

p5-value-gate: | $(BUILD)
	$(CC) -O2 -Wall -Wextra -Wno-unused-parameter -Wno-format -I. -Icore \
	    -o $(BUILD)/p5_value_gate tools/p5_value_gate.c -lpsapi -lm

ann-pipe-bench: | $(BUILD)
	$(CC) -O2 -Wall -Wextra -Wno-unused-parameter -Wno-format -I. -Icore \
	    -o $(BUILD)/ann_pipe_bench tools/ann_pipe_bench.c -lpsapi -lm

# Anchor-bucket router C port: project → route → exact-rank on SIFT1M.
# Artifacts from python proof: build/sift1m_c/ (export via build/export_hier_c.py)
anchor-route: | $(BUILD)
	@test -f build/sift1m/sift/sift_base.fvecs || { echo "  (skip: SIFT1M not in build/sift1m)"; exit 0; }
	@test -f build/sift1m_c/C1.bin || { echo "  (skip: run python build/export_hier_c.py first)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-format \
	    -I . -I core -o $(BUILD)/anchor_route_cli tools/anchor_route_cli.c -lm
	./$(BUILD)/anchor_route_cli 1000

# Anchor arena: S1-S5 build/steady standings + A3 frustum ray-order top-k (measured).
anchor-arena: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare \
	    -I . -I include -I core -o $(BUILD)/anchor_arena tools/anchor_arena.c -lws2_32 -lpsapi -lm
	./$(BUILD)/anchor_arena

# P0/P1 semantic Hyper Address vertical slice and brute-force comparison.
semantic-route-bench: | $(BUILD)
	$(CC) $(CFLAGS) -o $(BUILD)/semantic_route_bench tools/semantic_route_bench.c $(LDFLAGS)
	./$(BUILD)/semantic_route_bench

# Geometry probe for the equal-triangle / inward-semicircle construction.
equal-triangle-semicircle: | $(BUILD)
	$(CC) $(CFLAGS) -o $(BUILD)/test_equal_triangle_semicircle tests/test_equal_triangle_semicircle.c -lm
	./$(BUILD)/test_equal_triangle_semicircle

# Use the construction as a computed ternary route, not as storage.
equal-triangle-route: | $(BUILD)
	$(CC) $(CFLAGS) -o $(BUILD)/test_equal_triangle_route tests/test_equal_triangle_route.c
	./$(BUILD)/test_equal_triangle_route

# Compose the ternary triangle route with the experimental Wang 12x6 model.
triangle-wang-snap: | $(BUILD)
	$(CC) $(CFLAGS) -o $(BUILD)/test_triangle_wang_snap tests/test_triangle_wang_snap.c
	./$(BUILD)/test_triangle_wang_snap

triangle-field-equivalence: | $(BUILD)
	$(CC) $(CFLAGS) -o $(BUILD)/test_triangle_field_equivalence tests/test_triangle_field_equivalence.c
	./$(BUILD)/test_triangle_field_equivalence

# Consumer experiment: feed hyper address cells through the existing Wang/GNN gate.
hyper-wang-consumer: | $(BUILD)
	$(CC) $(CFLAGS) -o $(BUILD)/test_hyper_wang_consumer tests/test_hyper_wang_consumer.c -lm
	./$(BUILD)/test_hyper_wang_consumer

# Exhaustive cube-corner / two-tetra incidence proof for the overlay hypothesis.
cube-two-tetra-incidence: | $(BUILD)
	$(CC) $(CFLAGS) -o $(BUILD)/test_cube_two_tetra_incidence tests/test_cube_two_tetra_incidence.c
	./$(BUILD)/test_cube_two_tetra_incidence

# KV logical-delta: base dump + token-id chain restores byte-identical state
# (serializer re-packs globally so byte-prefix is dead; decode determinism
# makes token-id deltas exact). Proves RESULT == FULL + wrong-base diverges.
kv-delta-proof: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found)"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/test_kv_delta tests/test_kv_delta.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lm
	PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/test_kv_delta $(LLAMA_GGUF)

# Tesspack graft: load original + tesspack-graft GGUF, compare logits+tokens bitwise
# Note: uses cmd.exe to run test (MSYS2 sh cannot resolve Windows DLLs correctly)
tesspack-graft-llama: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found)"; exit 0; }
	@test -f $(MOE_GGUF) || { echo "  (skip: $(MOE_GGUF) not found)"; exit 0; }
	@test -f F:/model/moe_tesspack_graft.gguf || { echo "  (skip: tesspack graft GGUF not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/test_tesspack_graft_llama tests/test_tesspack_graft_llama.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	cmd //c "set PATH=$(LLAMA_DLL);%PATH%&& $(BUILD)\test_tesspack_graft_llama.exe $(MOE_GGUF) F:/model/moe_tesspack_graft.gguf $(LLAMA_DLL)"

# Tesspack view: assemble from .tesspack (mmap) + inference verification
tess-view: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found)"; exit 0; }
	@test -f $(MOE_GGUF) || { echo "  (skip: $(MOE_GGUF) not found)"; exit 0; }
	@test -f F:/model/qwen3moe.tesspack || { echo "  (skip: .tesspack not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/tesspack_llama_view.exe tools/tesspack_llama_view.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	cmd //c "set PATH=$(LLAMA_DLL);%PATH%&& $(BUILD)\tesspack_llama_view.exe $(MOE_GGUF) F:/model/qwen3moe.tesspack F:/model/moe_tessview_out.gguf $(LLAMA_DLL)"

# Tesspack stream view: llama fed directly from .tesspack via per-tensor
# callback (no graft file) — load ms + decode tok/s vs plain GGUF baseline
tess-stream-view: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found)"; exit 0; }
	@test -f $(MOE_GGUF) || { echo "  (skip: $(MOE_GGUF) not found)"; exit 0; }
	@test -f F:/model/qwen3moe.tesspack || { echo "  (skip: .tesspack not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/tesspack_stream_view.exe tools/tesspack_stream_view.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	cmd //c "set PATH=$(LLAMA_DLL);%PATH%&& $(BUILD)\tesspack_stream_view.exe $(MOE_GGUF) F:/model/qwen3moe.tesspack $(LLAMA_DLL)"

# Tesspack bridge: real run against llama.cpp b13532 (CUDA build on this machine).
# Overrides: make tess-bridge TESS_PACK=<pack> TESS_GGUF=<gguf> [TESS_NGPU=99 TESS_BUFT=host]
# Defaults point at the tiny ring16 proof pack; LLAMA_INC/LLAMA_DLL (I:/llama, dead)
# are NOT used here. -DGGML_TYPE_SIZE_DECL required with b13532 headers (c90801f proof).
TESS_BRIDGE_SRC ?= D:/llama/llama.cpp-b13532-src
TESS_BRIDGE_DLL ?= $(TESS_BRIDGE_SRC)/build-msvc-cuda/bin
TESS_PACK ?= $(BUILD)/tiny_ring16.tesspack
TESS_GGUF ?= $(BUILD)/tiny_f16.gguf
TESS_NGPU ?= 0
TESS_NGPU_A ?= 0
TESS_BUFT ?= cpu
tess-bridge: | $(BUILD)
	@test -f $(TESS_BRIDGE_DLL)/llama.dll || { echo "  (skip: b13532 DLLs not found in $(TESS_BRIDGE_DLL))"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -DGGML_TYPE_SIZE_DECL \
	    -I core -I core/infra -I $(TESS_BRIDGE_SRC)/include -I $(TESS_BRIDGE_SRC)/ggml/include -o $(BUILD)/tesspack_bridge.exe tools/tesspack_bridge.c \
	    $(TESS_BRIDGE_DLL)/llama.dll $(TESS_BRIDGE_DLL)/ggml.dll $(TESS_BRIDGE_DLL)/ggml-base.dll -lzstd -lm -lpsapi
	@test -f $(TESS_PACK) || { echo "  (built bridge; pack not found: $(TESS_PACK) — pass TESS_PACK=...)"; exit 0; }
	cmd //c "set PATH=$(TESS_BRIDGE_DLL);%PATH%&& set TESS_NGEN=$(if $(TESS_NGEN),$(TESS_NGEN),8)&& set TESS_NGPU=$(TESS_NGPU)&& set TESS_NGPU_A=$(TESS_NGPU_A)&& set TESS_BUFT=$(TESS_BUFT)&& set TESS_PIPELINE=$(if $(TESS_PIPELINE),$(TESS_PIPELINE),0)&& set TESS_GEARSHIFT=$(if $(TESS_GEARSHIFT),$(TESS_GEARSHIFT),0)&& $(BUILD)\tesspack_bridge.exe $(TESS_PACK) $(TESS_GGUF) $(TESS_BRIDGE_DLL)"

# Tesspack server: OpenAI-compatible HTTP API served directly from .tesspack
tess-server: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/tesspack_server.exe tools/tesspack_server.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm -lpsapi -lws2_32

# Breathe view: MEM_RESERVE + per-tensor MEM_COMMIT (no 5.2GB allocation)
breathe-view: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found)"; exit 0; }
	@test -f $(MOE_GGUF) || { echo "  (skip: $(MOE_GGUF) not found)"; exit 0; }
	@test -f F:/model/qwen3moe.tesspack || { echo "  (skip: .tesspack not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/tesspack_breathe_view.exe tools/tesspack_breathe_view.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lpsapi -lzstd -lm
	cmd //c "set PATH=$(LLAMA_DLL);%PATH%&& $(BUILD)\tesspack_breathe_view.exe $(MOE_GGUF) F:/model/qwen3moe.tesspack $(LLAMA_DLL)"

# BreathingFS tensor pipeline: seeker → frustum route → tensor prefetch
bfs-tensor-pipeline: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -o $(BUILD)/bfs_tensor_pipeline.exe tools/bfs_tensor_pipeline.c -lpsapi

bfs-gguf-frustum: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -o $(BUILD)/bfs_gguf_frustum.exe tools/bfs_gguf_frustum.c

# BFS residency RSS receipt: reserve=0 physical, commit=K pages, delete=0
bfs-residency: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -o $(BUILD)/bfs_residency_rss.exe tools/bfs_residency_rss.c
	./$(BUILD)/bfs_residency_rss.exe 8

# ── Scale-follow: sequential vs random page-touch on a .tesspack ──
# Proves the mmap window follows the layer pointer (window memory, not full
# load). HDD-safe: random phase bounded by --sample 8192 / --time 60 s.
# Override: make scale-follow MOE_TESSPACK=<path> · args pass through ARGS=
scale-follow: | $(BUILD)
	$(CC) -O2 -Wall -Wno-unused-parameter -Wno-format -I. -Icore -o $(BUILD)/test_scale_follow.exe tools/test_scale_follow.c -lpsapi
	@test -f "$(MOE_TESSPACK)" || { echo "  (skip: $(MOE_TESSPACK) not found)"; exit 0; }
	./$(BUILD)/test_scale_follow.exe $(MOE_TESSPACK) $(ARGS)

# ── Real generation through the graft (multi-token, greedy) ──
# Uses the same llama.cpp DLLs as graft-llama; skips if they are absent.
graft-gen: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/gguf_graft_generate tools/gguf_graft_generate.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/gguf_graft_generate $(LLAMA_GGUF) "The capital of France is" 40

# ── Field-baked graft: body FROM the KIS field (not the mmap) ──
# Writes tensor bytes into the window chain, rebuilds a GGUF from the field,
# and proves llama.cpp generation is bitwise identical to the original.
graft-field: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/gguf_graft_field tools/gguf_graft_field.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/gguf_graft_field $(LLAMA_GGUF) "The capital of France is" 40

# ── Hybrid store graft: big → contiguous field · tiny → DtSlotRegion ──
# Wires the hybrid layout (BENCH Workload 3/4) into the graft path: tiny
# tensors go through size-classed DtSlotRegion (direct address), big through
# the contiguous window chain; rebuilds a GGUF and proves generation bitwise.
graft-hybrid: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/gguf_graft_hybrid tools/gguf_graft_hybrid.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/gguf_graft_hybrid $(LLAMA_GGUF) "The capital of France is" 40

# ── RID graft (MAINLINE): RID slots -> DtSlotRegion -> llama.cpp ──
# Model bytes baked into a twin slot region through 3 language views
# (pent/tri/snub), unfolded back byte-identical, then real llama b9733
# generation proves tokens identical + logits bitwise. Damage drill included.
rid-graft: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/geo_rid_graft tools/geo_rid_graft.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/geo_rid_graft $(LLAMA_GGUF) "The capital of France is" 40

# ── GeoFS on RID slot region: persistent FS layer ──
geofs-rid: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare \
	    -I core -o $(BUILD)/geofs_rid tools/geofs_rid.c -lm
	./$(BUILD)/geofs_rid

# ── llama KV/state ⇄ RID slot region ──
kv-rid: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -I I:/llama/include -o $(BUILD)/kv_rid_serve tools/kv_rid_serve.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	cmd //c "set PATH=$(LLAMA_DLL);%PATH%&& $(BUILD)\\kv_rid_serve.exe $(LLAMA_GGUF) \"The capital of France is\" 24 build/kv_slot.twin $(LLAMA_DLL)"

# ── Full GGUF file roundtrip through RID slot region ──
# Pure file roundtrip (no inference): entire GGUF → slot region → readback
# byte-identical + full rebuild via 3 language views + damage drill.
gguf-roundtrip: | $(BUILD)
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare \
	    -I core -o $(BUILD)/gguf_roundtrip tools/gguf_roundtrip.c -lm
	./$(BUILD)/gguf_roundtrip $(LLAMA_GGUF)

# ── 10th language: OCTFOLD (8-fold ladder) — G1-G6 ──
# Parked experiment: experiments/octfold-8fold-2026-10-14/ (REPORT.md + probes + evidence/).
# G1-G5 probe + G6 full GGUF roundtrip + multi-view bridge (bake once, serve all).
OCTFOLD_DIR := experiments/octfold-8fold-2026-10-14

octfold-probe: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter \
	    -o $(BUILD)/octfold_view_probe $(OCTFOLD_DIR)/octfold_view_probe.c
	./$(BUILD)/octfold_view_probe

octfold-roundtrip: | $(BUILD)
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter \
	    -I core -o $(BUILD)/octfold_roundtrip $(OCTFOLD_DIR)/octfold_roundtrip.c -lm
	./$(BUILD)/octfold_roundtrip $(LLAMA_GGUF)

octfold-bridge: | $(BUILD)
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter \
	    -I core -o $(BUILD)/octfold_bridge $(OCTFOLD_DIR)/octfold_bridge_probe.c -lm
	./$(BUILD)/octfold_bridge $(LLAMA_GGUF)

octfold-tolerance: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter \
	    -o $(BUILD)/octfold_tolerance $(OCTFOLD_DIR)/octfold_tolerance_probe.c -lm
	./$(BUILD)/octfold_tolerance

octfold-hybrid: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare \
	    -o $(BUILD)/octfold_hybrid_bench $(OCTFOLD_DIR)/octfold_hybrid_bench.c -lm
	./$(BUILD)/octfold_hybrid_bench

octfold: octfold-probe octfold-roundtrip octfold-bridge octfold-tolerance octfold-hybrid

# ── MoE Expert Bake: GGUF → DtSlotRegion roundtrip ──
# Reads any GGUF, stores attn projection tensors via geometric addressing,
# loads back lossless. Proves moe_expert_addr.h + moe_expert_store.h work on real weights.
moe-bake: | $(BUILD)
	@test -f $(MOE_GGUF) || { echo "  (skip: $(MOE_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare \
	    -I core -I core/infra -o $(BUILD)/moe_expert_bake tools/moe_expert_bake.c -lm
	./$(BUILD)/moe_expert_bake "$(MOE_GGUF)"

# ── MoE Expert Graft: bake + graft GGUF + inference comparison ──
# Stores attn projection weights via geometric addressing, rebuilds a valid GGUF
# from pool data + source header, loads with llama.cpp, compares logits + tokens.
moe-graft: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found)"; exit 0; }
	@test -f $(MOE_GGUF) || { echo "  (skip: $(MOE_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I core/infra -I $(LLAMA_INC) -o $(BUILD)/moe_expert_graft tools/moe_expert_graft.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lm
	PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/moe_expert_graft "$(MOE_GGUF)" "$(LLAMA_DLL)" "The capital of France is"

# ── MoE Expert Streaming: load only router-selected experts ──
# Reads baked region, extracts top-k expert slices per layer, byte-verifies.
moe-stream: | $(BUILD)
	@test -f $(MOE_GGUF) || { echo "  (skip: $(MOE_GGUF) not found)"; exit 0; }
	@test -f moe_expert_region.bin || { echo "  (skip: moe_expert_region.bin not found — run moe-bake first)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I core -I core/infra -I $(LLAMA_INC) -o $(BUILD)/moe-stream tools/moe_expert_stream.c -lm
	./$(BUILD)/moe-stream "$(MOE_GGUF)" 0

# ── MoE Routing Integration: route → serve → inference ──
# Runs router gate per layer → selects top-K experts → rebuilds GGUF
# with routed experts from DtSlotRegion → loads through llama.cpp.
# Proves the full bake → route → serve → inference pipeline.
moe-route: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found)"; exit 0; }
	@test -f $(MOE_GGUF) || { echo "  (skip: $(MOE_GGUF) not found)"; exit 0; }
	@test -f moe_expert_region.bin || { echo "  (skip: moe_expert_region.bin not found — run moe-bake first)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I core/infra -I $(LLAMA_INC) -o $(BUILD)/moe_expert_route tools/moe_expert_route.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lm
	PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/moe_expert_route "$(MOE_GGUF)" "$(LLAMA_DLL)" "The capital of France is"

# ── Tess Bake: GGUF → .tess encode ──
# Encodes each tensor into a .tess file with stride-37 scatter + CRC-64.
TESS_GGUF ?= $(LLAMA_GGUF)
tess-bake: | $(BUILD)
	@test -f "$(TESS_GGUF)" || { echo "  (skip: $(TESS_GGUF) not found)"; exit 0; }
	$(CC) -O2 -Wall -Wno-unused-parameter -I core -o $(BUILD)/tess_bake tools/tess_bake.c -lm
	@mkdir -p tess_out
	./$(BUILD)/tess_bake "$(TESS_GGUF)" tess_out

# ── Tess Load: .tess → raw weights (verify + decode) ──
#    --dram flag: decode into DRamTile slot region (zero-copy)
tess-load: | $(BUILD)
	@ls tess_out/*.tess >/dev/null 2>&1 || { echo "  (skip: no .tess files in tess_out/ — run tess-bake first)"; exit 0; }
	$(CC) -O2 -Wall -I core -I core/infra -o $(BUILD)/tess_load tools/tess_load.c -lm
	@for f in tess_out/*.tess; do \
	    echo "── $$f ──"; \
	    ./$(BUILD)/tess_load "$$f" "/dev/null" 2>&1 || true; \
	done

# ── Tess Load DRam: decode .tess → DRamTile slot region ──
tess-load-dram: | $(BUILD)
	@ls tess_out/*.tess >/dev/null 2>&1 || { echo "  (skip: no .tess files — run tess-bake first)"; exit 0; }
	$(CC) -O2 -Wall -I core -I core/infra -o $(BUILD)/tess_load tools/tess_load.c -lm
	@for f in tess_out/*.tess; do \
	    echo "── $$f (DRAM) ──"; \
	    ./$(BUILD)/tess_load "$$f" --dram 2>&1 || true; \
	done

# ── Tess Roundtrip: bake → load → compare bytes ──
tess-roundtrip: tess-bake | $(BUILD)
	@test -f "$(TESS_GGUF)" || { echo "  (skip: $(TESS_GGUF) not found)"; exit 0; }
	$(CC) -O2 -Wall -Wno-unused-parameter -I core -o $(BUILD)/tess_roundtrip tools/tess_roundtrip.c -lm
	@echo "=== Roundtrip: SmolLM2 token_embd ==="
	./$(BUILD)/tess_roundtrip "$(TESS_GGUF)" "token_embd.weight" tess_out
	@echo "=== Roundtrip: SmolLM2 blk.0.attn_q ==="
	./$(BUILD)/tess_roundtrip "$(TESS_GGUF)" "blk.0.attn_q.weight" tess_out

# ── Tess Assemble: .tess files → reconstruct GGUF ──
tess-assemble: tess-bake | $(BUILD)
	@test -f "$(TESS_GGUF)" || { echo "  (skip: $(TESS_GGUF) not found)"; exit 0; }
	$(CC) -O2 -Wall -Wno-unused-parameter -I core -o $(BUILD)/tess_assemble tools/tess_assemble.c -lm
	./$(BUILD)/tess_assemble "$(TESS_GGUF)" tess_out tess_out/assembled.gguf

# ── Tesspack Assemble: .tesspack → standalone GGUF (no source GGUF needed) ──
# Usage: make tesspack-assemble TESSPACK=<path> OUTPUT=<path>
TESSPACK ?= I:/model/qwen3-0.6b-q8_0.tesspack
TESSPACK_OUT ?= $(BUILD)/assembled_from_pack.gguf
tesspack-assemble: | $(BUILD)
	@test -f "$(TESSPACK)" || { echo "  (skip: $(TESSPACK) not found)"; exit 0; }
	$(CC) -O2 -Wall -I core -o $(BUILD)/tesspack_assemble tools/tesspack_assemble.c -lm
	./$(BUILD)/tesspack_assemble "$(TESSPACK)" "$(TESSPACK_OUT)"
	@echo "✅ tesspack_assemble → $(TESSPACK_OUT)"

# ── Tess Stream: .tess capo streaming reader ──
tess-stream: | $(BUILD)
	$(CC) -O2 -Wall -I core -I core/infra -o $(BUILD)/tess_stream tools/tess_load_stream.c -lm
	@echo "✅ tess_stream ready → ./$(BUILD)/tess_stream <file.tess> <info|load|range|scan>"
	@$(CC) -O2 -Wall -I core -I core/infra -o $(BUILD)/test_tess_stream tests/test_tess_stream.c -lm && ./$(BUILD)/test_tess_stream

# ── Tess ↔ MoE Bridge: .tess capo → DtSlotRegion expert slot (synthetic demo) ──
tess-moe-bridge: | $(BUILD)
	$(CC) -O2 -Wall -I core -I core/infra -o $(BUILD)/test_tess_moe_bridge tests/test_tess_moe_bridge.c -lm
	./$(BUILD)/test_tess_moe_bridge
	@echo "✅ tess ↔ MoE bridge verified"

# ── .tesspack: single-file container for .tess capos ──
tess-pack: | $(BUILD)
	$(CC) -O2 -Wall -I core -I core/infra -o $(BUILD)/tess_packer tools/tess_packer.c -lm
	@echo "✅ tess_packer ready → ./$(BUILD)/tess_packer <pack|info|unpack>"
	@$(CC) -O2 -Wall -I. -o $(BUILD)/test_tesspack tests/test_tesspack.c -lm && ./$(BUILD)/test_tesspack

# ── GGUF → .tesspack directly ──
tess-gguf-pack: | $(BUILD)
	$(CC) -O2 -std=c11 -Wno-format -I core -I include -I core/infra -I $(TESSPACK_E2E_LLAMA_INC) -o $(BUILD)/tess_gguf_pack tools/tess_gguf_pack.c -lm
	@echo "✅ tess_gguf_pack ready → ./$(BUILD)/tess_gguf_pack <gguf> <out.tesspack> [filter]"

# ── GGUF Stream Compare: byte-level verify assembled vs original ──
# Usage: make gguf-compare GGUF_A=<original> GGUF_B=<assembled>
GGUF_A ?= I:/model/Qwen3-0.6B-Q8_0.gguf
GGUF_B ?= $(BUILD)/assembled_from_pack.gguf
gguf-compare: | $(BUILD)
	$(CC) -O2 -Wall -Wextra -Wno-unused-parameter -I. -Icore -o $(BUILD)/gguf_stream_compare.exe tools/gguf_stream_compare.c -lm
	./$(BUILD)/gguf_stream_compare.exe "$(GGUF_A)" "$(GGUF_B)"

# ── Full E2E pipeline: GGUF → .tesspack → assemble → byte-verify ──
# Usage: make tesspack-e2e GGUF=<model.gguf>
TESSPACK_E2E_GGUF ?= I:/model/Qwen3-0.6B-Q8_0.gguf
TESSPACK_E2E_LLAMA_INC ?= I:/llama/include
tesspack-e2e: | $(BUILD)
	@echo "▶ Step 1: GGUF → .tesspack"
	$(CC) -O2 -std=c11 -Wno-format -I core -I include -I core/infra -I $(TESSPACK_E2E_LLAMA_INC) -o $(BUILD)/tess_gguf_pack.exe tools/tess_gguf_pack.c -lm
	./$(BUILD)/tess_gguf_pack.exe "$(TESSPACK_E2E_GGUF)" "$(BUILD)/e2e_test.tesspack"
	@echo "▶ Step 2: .tesspack → assembled GGUF"
	$(CC) -O2 -Wall -I core -o $(BUILD)/tesspack_assemble.exe tools/tesspack_assemble.c -lm
	./$(BUILD)/tesspack_assemble.exe "$(BUILD)/e2e_test.tesspack" "$(BUILD)/e2e_assembled.gguf"
	@echo "▶ Step 3: Byte-level verify (assembled vs original)"
	$(CC) -O2 -Wall -Wextra -Wno-unused-parameter -I. -Icore -o $(BUILD)/gguf_stream_compare.exe tools/gguf_stream_compare.c -lm
	./$(BUILD)/gguf_stream_compare.exe "$(TESSPACK_E2E_GGUF)" "$(BUILD)/e2e_assembled.gguf"
	@echo "✅ tesspack-e2e complete"

# ── MoE Streaming from .tesspack ──
moe-stream-pack: | $(BUILD)
	$(CC) -O2 -std=c11 -Wno-format -I core -I core/infra -o $(BUILD)/moe_stream_pack tools/moe_expert_stream_pack.c -lm
	@echo "✅ moe_stream_pack ready → ./$(BUILD)/moe_stream_pack <gguf> <tesspack> [layer]"

# ── Output on the +37 belt: model's token+logits stream → field ──
# Step ⑤: real generation through the field-built graft, then embed the
# captured output (tokens + full per-step logits) into the field in +37 belt
# serial order; read back and prove bitwise identity.
graft-belt: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/gguf_graft_belt tools/gguf_graft_belt.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	DWGLS_GGUF="$(LLAMA_GGUF)" DWGLS_LLAMA_DLL="$(LLAMA_DLL)" \
	  PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/gguf_graft_belt "$(LLAMA_GGUF)" "The capital of France is" 40

# ── Page field: tokenizer KV → field, graft header 5.9MB → ~20KB ──
# Tokenizer strings live in the window chain; the graft header only carries
# pointer keys. Serve = materialize full GGUF from the field and generate.
graft-page: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/gguf_graft_page tools/gguf_graft_page.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lm
	PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/gguf_graft_page $(LLAMA_GGUF) "The capital of France is" 40

# ── Lazy serve: KV in memory, field windows mmap'd on demand ──
# No 670MB materialization: gguf_init_from_buffer(no_alloc) parses the KV,
# llama_model_init_from_user's callback ZERO-COPIES (repoints t->data into
# the field mmap — pages fault in when ggml reads them at generation, not at
# load). Measures windows touched / page faults / residency per phase.
ZC2_RUN = I:/DWGLS-native-fs/build/llama_zc2
.PHONY: stage-zc2
stage-zc2:
	@powershell -NoProfile -ExecutionPolicy Bypass -File scripts/stage-zc2-dlls.ps1

lazy-serve: stage-zc2 | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	@mkdir -p $(BUILD)/backend_cpu
	@cp $(LLAMA_DLL)/ggml-base.dll $(LLAMA_DLL)/ggml-cpu-x64.dll $(BUILD)/backend_cpu/ 2>/dev/null || true
	@cp $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(BUILD)/backend_cpu/ 2>/dev/null || true
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I $(LLAMA_INC) -o $(BUILD)/gguf_lazy_serve tools/gguf_lazy_serve.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lpsapi -lws2_32 -lm
	# CPU-only backend dir: the implicit cwd/PATH scan reloads build/ggml-vulkan.dll
	# whose Vulkan_Host buft cannot wrap external field pointers (self-test L2/L4 FAIL).
	# Pass build/backend_cpu explicitly so the backend set is deterministic.
	@cp $(BUILD)/gguf_lazy_serve $(ZC2_RUN)/
	PATH="$(ZC2_RUN)" ./$(ZC2_RUN)/gguf_lazy_serve $(LLAMA_GGUF) "The capital of France is" 40 $(ZC2_RUN)/cpu

# Minimal control for user-owned mmap buffers; no field/tesspack path involved.
plain-user-mmap: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-format \
	    -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -o $(BUILD)/plain_user_mmap tools/plain_user_mmap.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lzstd -lm
	PATH="I:/llama/llama.cpp/build_zc2/bin/Release:$$PATH" ./$(BUILD)/plain_user_mmap $(LLAMA_GGUF) "The capital of France is" "I:/llama/llama.cpp/build_zc2/bin/Release" 16 35

bfs-user-mmap: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -o $(BUILD)/bfs_user_mmap tools/bfs_user_mmap.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lzstd -lm
	PATH="I:/llama/llama.cpp/build_zc2/bin/Release:$$PATH" ./$(BUILD)/bfs_user_mmap $(LLAMA_GGUF) "The capital of France is" "I:/llama/llama.cpp/build_zc2/bin/Release" 16 35

# Dual-model co-serve: 2 models, 1 process, per-model fields (M1 co-serve,
# M2 evict isolation, M3 recovery, M4 tokenizer analysis, M5 WS bound).
# NOTE: compile against the build_zc2 TREE headers, not $(LLAMA_INC):
# I:/llama/include drifted newer than the patched DLLs, shifting struct
# layout ("Unsupported ctx type" incident 2026-09-17). Runtime DLLs still
# resolve to staged build/*.dll (exe-dir wins).
dual-lazy-serve: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: llama DLLs not found — needs $(LLAMA_DLL))"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-format \
	    -I core -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -o $(BUILD)/dual_lazy_serve tools/dual_lazy_serve.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lzstd -lpsapi -lm
	PATH="$(LLAMA_DLL):$$PATH" ./$(BUILD)/dual_lazy_serve "I:/model/Qwen2.5-0.5B-Instruct-Q8_0.gguf" "F:/model/huihui-moe-1b-q4_k_m.gguf" "The capital of France is" 10

# ── Docs SVG re-render: .excalidraw masters → .svg (never drift) ──
# Source of truth = docs/*.excalidraw (editable in excalidraw.com / VS Code
# extension). Run after editing a master so the committed .svg stays in sync.
docs-svg:
	@echo "▶ render docs/*.excalidraw → docs/*.svg"
	python tools/render_excalidraw.py

# ── FGLS_vis: geometry visualizer + console ─────────────
GGUF ?= I:/model/SmolLM2-360M-Instruct.Q8_0.gguf

vis: $(BUILD)/gguf_tool.exe
	@echo "▶ FGLS_UI → http://127.0.0.1:5001  (GGUF: $(GGUF))"
	python tools/fgls_vis.py 5001 $(GGUF)

$(BUILD)/gguf_tool.exe: tools/gguf_tool.c tools/gguf_dump.c core/gguf_reader.h | $(BUILD)
	$(CC) $(CFLAGS) -o $(BUILD)/gguf_tool.exe tools/gguf_tool.c $(LDFLAGS)

# ── geo_net Barrett shift-mod6 probe (correctness domain + cycles + labels — manual) ──
geo_net_probe: tools/geo_net_probe.c | $(BUILD)
	@echo "▶ BUILD  geo_net_probe"
	$(CC) -O2 -Wall -Wextra -Wno-unused-parameter -Wno-format -o $(BUILD)/geo_net_probe tools/geo_net_probe.c
	@echo "✅ geo_net_probe ready → ./$(BUILD)/geo_net_probe"

# ── GeoSeed 2-register topology extraction probe (12-face labels, shift+mask — manual) ──
seed_label_probe: tools/seed_label_probe.c | $(BUILD)
	@echo "▶ BUILD  seed_label_probe"
	$(CC) -O2 -Wall -Wextra -Wno-unused-parameter -Wno-format -o $(BUILD)/seed_label_probe tools/seed_label_probe.c
	@echo "✅ seed_label_probe ready → ./$(BUILD)/seed_label_probe"

# ── T1.1b scale-predict → residual → gradient (manual) ──
scale_residual: tools/scale_residual_probe.c core/gguf_reader.h | $(BUILD)
	@echo "▶ BUILD  scale_residual_probe"
	$(CC) $(CFLAGS) -o $(BUILD)/scale_residual_probe tools/scale_residual_probe.c $(LDFLAGS)
	@echo "✅ scale_residual ready → ./$(BUILD)/scale_residual_probe --syn smooth|sine2d|noise <n> | --file <path> [cols] | --gguf <model> <tensor_idx>"

# ── T1.2 field trainer: evolutionary search เหนือ integer knobs (manual) ──
field_trainer: tools/field_trainer.c core/geo_ghost_envelope.h core/gguf_reader.h | $(BUILD)
	@echo "▶ BUILD  field_trainer"
	$(CC) $(CFLAGS) -o $(BUILD)/field_trainer tools/field_trainer.c $(LDFLAGS)
	@echo "✅ field_trainer ready → ./$(BUILD)/field_trainer --gguf <model> [--gens N] [--pop N] [--seed S] [--eval s,o,g,O,chunk]"

# ── T1.1c scale-predict residual ใน delta log (manual) ──
delta_log_residual: tools/delta_log_residual.c core/gguf_reader.h | $(BUILD)
	@echo "▶ BUILD  delta_log_residual"
	$(CC) $(CFLAGS) -o $(BUILD)/delta_log_residual tools/delta_log_residual.c $(LDFLAGS)
	@echo "✅ delta_log_residual ready → ./$(BUILD)/delta_log_residual --file <path> | --syn <kind> <n> | --gguf <model> <idx>"

# ── T1.1d Huffman จริงบน residual — เทียบ entropy bound (manual) ──
huff_delta_measure: tools/huff_delta_measure.c core/huff_codec.h core/gguf_reader.h | $(BUILD)
	@echo "▶ BUILD  huff_delta_measure"
	$(CC) $(CFLAGS) -o $(BUILD)/huff_delta_measure tools/huff_delta_measure.c $(LDFLAGS)
	@echo "✅ huff_delta_measure ready → ./$(BUILD)/huff_delta_measure --file <path> | --gguf <model> <idx> | --syn <kind> <n>"

# ── T1.2 wire champion knobs เข้า chain จริง — lossless byte-for-byte (manual) ──
cap_chain_scan: tools/cap_chain_scan.c core/geo_cap_account.h core/geo_ghost_lift.h core/geo_ghost_envelope.h | $(BUILD)
	@echo "▶ BUILD  cap_chain_scan"
	$(CC) $(CFLAGS) -o $(BUILD)/cap_chain_scan tools/cap_chain_scan.c $(LDFLAGS)
	@echo "✅ cap_chain_scan ready → ./$(BUILD)/cap_chain_scan <folder> | --gguf <model> [--stride S] [--offset O] [--gate G] [--orbit Q] [--chunk C]"

# ── T1.3 Triangular addressing probe — Nagy 2003/2004 B-distance vs stride-37 (manual) ──
triangular_addressing_probe: tools/triangular_addressing_probe.c | $(BUILD)
	@echo "▶ BUILD  triangular_addressing_probe"
	$(CC) $(CFLAGS) -o $(BUILD)/triangular_addressing_probe tools/triangular_addressing_probe.c $(LDFLAGS)
	@echo "✅ triangular_addressing_probe ready → ./$(BUILD)/triangular_addressing_probe"

# ── T1.3b lane addressing + rotation theorem + GGUF rule-cost (manual) ──
lane_field_probe: tools/lane_field_probe.c core/gguf_reader.h core/geo_ghost_envelope.h | $(BUILD)
	@echo "▶ BUILD  lane_field_probe"
	$(CC) $(CFLAGS) -o $(BUILD)/lane_field_probe tools/lane_field_probe.c $(LDFLAGS)
	@echo "✅ lane_field_probe ready → ./$(BUILD)/lane_field_probe [--gguf <model>]"

# ── §15.73/§15.78 wire CAP_RULE_* + walk-based read เข้า geofs read path —
# placement/admit/read กฎเดียว + อ่าน = เดินนาฬิกา (enter-anywhere) (manual) ──
rule_e2e: tools/rule_e2e.c core/geofs_core.h core/geo_ghost_lift.h core/geo_cap_account.h core/fibo_walk.h | $(BUILD)
	@echo "▶ BUILD  rule_e2e"
	$(CC) $(CFLAGS) -o $(BUILD)/rule_e2e tools/rule_e2e.c $(LDFLAGS)
	@echo "✅ rule_e2e ready → ./$(BUILD)/rule_e2e [file ≤4MB]"

# ── §15.74 delta-mode ghost: pred+ent เข้า ghost_read_rule + วัด footprint (manual) ──
ghost_delta_measure: tools/ghost_delta_measure.c core/ghost_delta.h core/geo_ghost_lift.h core/geo_cap_account.h | $(BUILD)
	@echo "▶ BUILD  ghost_delta_measure"
	$(CC) $(CFLAGS) -o $(BUILD)/ghost_delta_measure tools/ghost_delta_measure.c $(LDFLAGS)
	@echo "✅ ghost_delta_measure ready → ./$(BUILD)/ghost_delta_measure --file <path> | --syn <kind> <n> | --gguf <model> <idx>"

# ── GEAR microscope (end-state B): observation on the gear skeleton —
# route log ผ่านภาษาเฟือง {q,dc,dx}: wheel census + entropy + RIM share +
# zoom-out EVENT→TOOTH→RIM→FIELD · oracle M1-M6 (manual) ──
gear-dump: tools/gear_wire_dump.c core/gear_wire_bridge.h | $(BUILD)
	@echo "▶ BUILD  gear_wire_dump"
	$(CC) $(CFLAGS) -o $(BUILD)/gear_wire_dump tools/gear_wire_dump.c $(LDFLAGS)
	@echo "✅ gear-dump ready → ./$(BUILD)/gear_wire_dump <container> [--json]"

gear-microscope: tools/gear_microscope.c core/fan24_gear.h | $(BUILD)
	@echo "▶ BUILD  gear_microscope"
	$(CC) $(CFLAGS) -o $(BUILD)/gear_microscope tools/gear_microscope.c $(LDFLAGS)
	@echo "✅ gear_microscope ready → ./$(BUILD)/gear_microscope [--demo | --file <entry-dump> | --filex <full-field-dump>]"

# ── §15.75/§15.77 tied-embedding dedup + walk-based access: registry {id→home} —
# byte-identical tensors freeze ครั้งเดียว · walk นาฬิกาหา route ที่ live เหนือ dedup field ──
tied_dedup: tools/tied_dedup_chain.c core/tied_dedup.h core/fibo_walk.h core/gguf_box.h | $(BUILD)
	@echo "▶ BUILD  tied_dedup_chain"
	$(CC) $(CFLAGS) -o $(BUILD)/tied_dedup_chain tools/tied_dedup_chain.c $(LDFLAGS)
	@echo "✅ tied_dedup ready → ./$(BUILD)/tied_dedup_chain <model.gguf> [--dedup|--no-dedup|--both] [--no-walk]"

goldberg_probe: tools/goldberg_dual_probe.c core/geo_goldberg_store.h core/geo_goldberg_file.h core/geo_goldberg_decagram.h core/geo_goldberg_sphere.h core/infra/tring.h core/gguf_box.h core/geo_param_grid.h | $(BUILD)
	@echo "▶ BUILD  goldberg_dual_probe"
	$(CC) $(CFLAGS) -o $(BUILD)/goldberg_dual_probe tools/goldberg_dual_probe.c $(LDFLAGS)
	@echo "✅ goldberg_probe ready → ./$(BUILD)/goldberg_dual_probe <model.gguf> [--all]"

ggf_bench: tools/ggf_mmap_bench.c core/geo_goldberg_file.h core/geo_goldberg_store.h core/geo_goldberg_decagram.h core/geo_goldberg_sphere.h core/infra/tring.h | $(BUILD)
	@echo "▶ BUILD  ggf_mmap_bench"
	$(CC) $(CFLAGS) -o $(BUILD)/ggf_mmap_bench tools/ggf_mmap_bench.c $(LDFLAGS)
	@echo "✅ ggf_bench ready → ./$(BUILD)/ggf_mmap_bench <file.ggf>"

kv-park-bench: tools/kv_park_bench.c core/kv_geofs_bridge.h core/kv_remap.h core/kv_remap_rail.h core/geofs_core.h | $(BUILD)
	@echo "▶ BUILD  kv_park_bench"
	$(CC) $(CFLAGS) -o $(BUILD)/kv_park_bench tools/kv_park_bench.c $(LDFLAGS)
	@echo "✅ kv-park-bench ready → ./$(BUILD)/kv_park_bench"

kv-real-multiturn: tools/kv_real_multiturn_bench.c core/kv_dramtile_bridge.h core/kv_remap.h core/dramtile_store.h core/dramtile_store.c | $(BUILD)
	@echo "▶ BUILD  kv_real_multiturn_bench"
	$(CC) $(CFLAGS) -o $(BUILD)/kv_real_multiturn_bench tools/kv_real_multiturn_bench.c core/dramtile_store.c $(LDFLAGS)
	@echo "✅ kv-real-multiturn ready → ./$(BUILD)/kv_real_multiturn_bench <kvslots dir>"

kv-cold-base: tools/kv_cold_base.c core/kv_cold_base.h | $(BUILD)
	@echo "▶ BUILD  kv_cold_base (COLD-KV step 1: base HOLD)"
	$(CC) $(CFLAGS) -I core -I $(LLAMA_INC) -o $(BUILD)/kv_cold_base tools/kv_cold_base.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lm
	@echo "✅ kv-cold-base ready → ./$(BUILD)/kv_cold_base <model.gguf> [out.kvcb]"

kv-cold-delta: tools/kv_cold_delta.c core/kv_cold_base.h | $(BUILD)
	@echo "▶ BUILD  kv_cold_delta (COLD-KV step 2: token-suffix spill)"
	$(CC) $(CFLAGS) -I core -I $(LLAMA_INC) -o $(BUILD)/kv_cold_delta tools/kv_cold_delta.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lm
	@echo "✅ kv-cold-delta ready → ./$(BUILD)/kv_cold_delta <model.gguf> [outdir] [backend_dir]"

kv-cold-reanchor: tools/kv_cold_reanchor.c core/kv_cold_base.h | $(BUILD)
	@echo "▶ BUILD  kv_cold_reanchor (COLD-KV step 3: re-anchor @10 + L2)"
	$(CC) $(CFLAGS) -I core -I $(LLAMA_INC) -o $(BUILD)/kv_cold_reanchor tools/kv_cold_reanchor.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lm
	@echo "✅ kv-cold-reanchor ready → ./$(BUILD)/kv_cold_reanchor <model.gguf> [outdir] [backend_dir]"

# Patched build_zc2 variants (proven 2026-09-26: CHAIN1+CHAIN2 PASS, re-anchor LICENSED).
kv-cold-delta-zc2: tools/kv_cold_delta.c core/kv_cold_base.h | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -o $(BUILD)/kv_cold_delta_zc2 tools/kv_cold_delta.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lm
	PATH="I:/llama/llama.cpp/build_zc2/bin/Release:$$PATH" ./$(BUILD)/kv_cold_delta_zc2 $(LLAMA_GGUF) build/kvslots-zc2 "I:/llama/llama.cpp/build_zc2/bin/Release"

kv-cold-reanchor-zc2: tools/kv_cold_reanchor.c core/kv_cold_base.h | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -o $(BUILD)/kv_cold_reanchor_zc2 tools/kv_cold_reanchor.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lm
	PATH="I:/llama/llama.cpp/build_zc2/bin/Release:$$PATH" ./$(BUILD)/kv_cold_reanchor_zc2 $(LLAMA_GGUF) build/kvslots-reanchor-zc2 "I:/llama/llama.cpp/build_zc2/bin/Release" k8v4 35

# SID drives llama resume: cold-KV chain travels through TensorMemStore.
sid-kv-resume-zc2: tools/sid_kv_resume.c core/kv_cold_base.h | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include \
	    -I sid \
	    -o $(BUILD)/sid_kv_resume_zc2 tools/sid_kv_resume.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lm
	PATH="I:/llama/llama.cpp/build_zc2/bin/Release:$$PATH" ./$(BUILD)/sid_kv_resume_zc2 $(LLAMA_GGUF) build/kvslots-sid "I:/llama/llama.cpp/build_zc2/bin/Release"

# SID re-anchor: free-run 20 steps, HOLD@10 into SID, resume from SID.
sid-kv-reanchor-zc2: tools/sid_kv_reanchor.c core/kv_cold_base.h | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include \
	    -I sid \
	    -o $(BUILD)/sid_kv_reanchor_zc2 tools/sid_kv_reanchor.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lm
	PATH="I:/llama/llama.cpp/build_zc2/bin/Release:$$PATH" ./$(BUILD)/sid_kv_reanchor_zc2 $(LLAMA_GGUF) build/kvslots-sid "I:/llama/llama.cpp/build_zc2/bin/Release"

# SID eviction: compact lineage to live set, prove resume from compacted file.
sid-kv-compact-zc2: tools/sid_kv_compact.c core/kv_cold_base.h | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	@test -f $(LLAMA_GGUF) || { echo "  (skip: $(LLAMA_GGUF) not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include \
	    -I sid \
	    -o $(BUILD)/sid_kv_compact_zc2 tools/sid_kv_compact.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lm
	PATH="I:/llama/llama.cpp/build_zc2/bin/Release:$$PATH" ./$(BUILD)/sid_kv_compact_zc2 $(LLAMA_GGUF) build/kvslots-sid "I:/llama/llama.cpp/build_zc2/bin/Release"

# OpenAI-compatible HTTP serve straight from .tesspack (dense path proven
# 2026-09-26 on Qwen2.5-0.5B: /health + /v1/completions coherent output).
# MoE router join + KV park path NOT wired (open v1 work, dense-only).
tesspack-server-zc2: tools/tesspack_server.c | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I core -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include \
	    -o $(BUILD)/tesspack_server tools/tesspack_server.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lws2_32 -lpsapi -lm
	@echo "✅ tesspack_server ready → ./$(BUILD)/tesspack_server <pack> [port] [dll_dir] [source_gguf]"

# Wired 2026-09-26 (quickreview): documented entry points / probes that had
# no build rule. Build-only targets — run manually with model/pack args.
# tools/tess_capo_verify.c ported 2026-09-26 from stale .capo-file +
# hash-guess to GgufReader + .tesspack spot-check (ONION→scatter→residual).
probe-moe-assemble: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/probe_moe_assemble tools/probe_moe_assemble.c -lm
	@echo "✅ probe_moe_assemble ready → ./$(BUILD)/probe_moe_assemble <gguf> <tesspack>"

# MoE router-join dry run: gate→top-K per layer from .tesspack, no inference.
# Prints the join decision table the server needs (decode vs skip per layer).
moe-route-dry: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/moe_route_dry tools/moe_route_dry.c -lm
	@echo "✅ moe_route_dry ready → ./$(BUILD)/moe_route_dry <gguf> <tesspack> [topk]"

field-qa: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/field_qa tools/field_qa.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ field_qa ready → ./$(BUILD)/field_qa"

geo-field-query: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/geo_field_query tools/geo_field_query.c -lm
	@echo "✅ geo_field_query ready → ./$(BUILD)/geo_field_query"

frustum-real: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/frustum_real tools/frustum_real.c -lm
	@echo "✅ frustum_real ready → ./$(BUILD)/frustum_real <field.bin> <source.gguf> [max_tensors]"

verify-field: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/verify_field tools/verify_field.c -lm
	@echo "✅ verify_field ready → ./$(BUILD)/verify_field <field.bin> <source.gguf> [filter]"

field-address: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/field_address tools/field_address.c -lm
	@echo "✅ field_address ready → ./$(BUILD)/field_address <field.bin> [name-filter]"

field-resolve: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/field_resolve tools/field_resolve.c -lm -lws2_32
	@echo "✅ field_resolve ready → ./$(BUILD)/field_resolve <field.bin> [filter] [source.gguf] [--selfcheck]"

forage-real: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/forage_real tools/forage_real.c -lm
	@echo "✅ forage_real ready → ./$(BUILD)/forage_real <hier_dir> <sift_dir> [nq] [topb] [topk]"

minor-forage: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/minor_forage_probe tools/minor_forage_probe.c -lm
	@echo "✅ minor_forage_probe ready → ./$(BUILD)/minor_forage_probe [--real <hier_dir> <sift_dir> [nq] [topb]]"

maze-walk: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/maze_walk_cli tools/maze_walk_cli.c -lm
	@echo "✅ maze_walk_cli ready → ./$(BUILD)/maze_walk_cli"

kv-delta-map: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/kv_delta_map tools/kv_delta_map.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ kv_delta_map ready → ./$(BUILD)/kv_delta_map"

kv-lease-cli: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -I . -I core \
	    -o $(BUILD)/kv_lease_cli tools/kv_lease_cli.c -lm
	@echo "✅ kv_lease_cli ready → ./$(BUILD)/kv_lease_cli"

# temporal KV host: the writer/reader of the frame log (kv-blobs + log.jsonl).
# Links the prebuilt Vulkan set directly (no import libs ship with it).
kv-temporal-llama: | $(BUILD)
	@test -f $(LLAMA_DLL)/llama.dll || { echo "  (skip: $(LLAMA_DLL)/llama.dll not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare \
	    -I . -I core -I $(LLAMA_INC) \
	    -o $(BUILD)/kv_temporal_llama tools/kv_temporal_llama.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll -lm -lws2_32
	@echo "✅ kv_temporal_llama ready → ./$(BUILD)/kv_temporal_llama <model.gguf> <dir> <backend> <turns> [run|append|seek=N]"

kv-temporal-test: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -I core \
	    -o $(BUILD)/kv_temporal_test tests/kv_temporal_test.c -lm
	@./$(BUILD)/kv_temporal_test

kv-quant-3level: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/kv_quant_3level tools/kv_quant_3level.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ kv_quant_3level ready → ./$(BUILD)/kv_quant_3level"

kv-quant-threshold: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/kv_quant_threshold tools/kv_quant_threshold.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ kv_quant_threshold ready → ./$(BUILD)/kv_quant_threshold"

lora-accuracy-probe: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/lora_accuracy_probe tools/lora_accuracy_probe.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ lora_accuracy_probe ready → ./$(BUILD)/lora_accuracy_probe"

lora-diverge-probe: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/lora_diverge_probe tools/lora_diverge_probe.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ lora_diverge_probe ready → ./$(BUILD)/lora_diverge_probe"

merge-probe: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/merge_probe tools/merge_probe.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ merge_probe ready → ./$(BUILD)/merge_probe"

tesspack-verify: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/tesspack_verify tools/tesspack_verify.c -lm
	@echo "✅ tesspack_verify ready → ./$(BUILD)/tesspack_verify"

tess-capo-verify: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/tess_capo_verify tools/tess_capo_verify.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ tess_capo_verify ready → ./$(BUILD)/tess_capo_verify <model.gguf> <pack.tesspack> [--sample N]"

tesspack-verify-pure-c: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/tesspack_verify_pure_c tools/tesspack_verify_pure_c.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ tesspack_verify_pure_c ready → ./$(BUILD)/tesspack_verify_pure_c"

tess-verify-tensor: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/tess_verify_tensor tools/tess_verify_tensor.c -lm
	@echo "✅ tess_verify_tensor ready → ./$(BUILD)/tess_verify_tensor"

mem-reserve-test: | $(BUILD)
	@test -f I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll || { echo "  (skip: patched build_zc2 DLLs not found)"; exit 0; }
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format \
	    -I . -I core -I core/infra -I I:/llama/llama.cpp/include -I I:/llama/llama.cpp/ggml/include -I sid \
	    -o $(BUILD)/mem_reserve_test tools/mem_reserve_test.c \
	    I:/llama/llama.cpp/build_zc2/bin/Release/llama.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml.dll I:/llama/llama.cpp/build_zc2/bin/Release/ggml-base.dll \
	    I:/llama/llama.cpp/build_zc2/bin/Release/ggml-cpu-x64.dll -lpsapi -lm
	@echo "✅ mem_reserve_test ready → ./$(BUILD)/mem_reserve_test"

moe-expert-demo: | $(BUILD)
	$(CC) -O2 -std=c11 -Wall -Wno-unused-parameter -Wno-format \
	    -I . -I core -I core/infra -o $(BUILD)/moe_expert_demo tools/moe_expert_demo.c -lm
	@echo "✅ moe_expert_demo ready → ./$(BUILD)/moe_expert_demo"

kv-cold-prefix: tools/kv_cold_prefix.c core/kv_cold_base.h | $(BUILD)
	@echo "▶ BUILD  kv_cold_prefix (COLD-KV step 4: prefix-shared base)"
	$(CC) $(CFLAGS) -I core -I $(LLAMA_INC) -o $(BUILD)/kv_cold_prefix tools/kv_cold_prefix.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lm
	@echo "✅ kv-cold-prefix ready → ./$(BUILD)/kv_cold_prefix save|loadA|loadB [model] [outdir] [backend]"

kv-cold-chat: tools/kv_cold_chat.c core/kv_cold_base.h | $(BUILD)
	@echo "▶ BUILD  kv_cold_chat (cold-KV interactive chat wiring)"
	$(CC) $(CFLAGS) -I core -I $(LLAMA_INC) -o $(BUILD)/kv_cold_chat tools/kv_cold_chat.c \
	    $(LLAMA_DLL)/llama.dll $(LLAMA_DLL)/ggml.dll $(LLAMA_DLL)/ggml-base.dll \
	    $(LLAMA_DLL)/ggml-cpu-x64.dll -lm
	@echo "✅ kv-cold-chat ready → ./$(BUILD)/kv_cold_chat [model.gguf] [outdir] [backend_dir]"

ggf_ckpt: tools/ggf_checkpoint_replay.c core/geo_ggf_ckpt.h core/geo_ggf_walk.h core/geo_goldberg_file.h core/tied_dedup.h core/gguf_box.h | $(BUILD)
	@echo "▶ BUILD  ggf_checkpoint_replay"
	$(CC) $(CFLAGS) -o $(BUILD)/ggf_checkpoint_replay tools/ggf_checkpoint_replay.c $(LDFLAGS)
	@echo "✅ ggf_ckpt ready → ./$(BUILD)/ggf_checkpoint_replay <model.gguf> --ckpt-dir <dir>"

ggf_fs: tools/ggf_fs_probe.c core/geo_ggf_fs.h core/geo_ggf_ckpt.h core/geo_ggf_walk.h core/geo_goldberg_file.h | $(BUILD)
	@echo "▶ BUILD  ggf_fs_probe"
	$(CC) $(CFLAGS) -o $(BUILD)/ggf_fs_probe tools/ggf_fs_probe.c $(LDFLAGS)
	@echo "✅ ggf_fs ready → ./$(BUILD)/ggf_fs_probe --mount <ckpt-dir> [--sweep r1 t1 r2 t2]"

bench-tesspack: tests/bench_tesspack.c core/geo_tess_container.h | $(BUILD)
	@echo "▶ BUILD  bench_tesspack"
	$(CC) -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-macro-redefined -Wno-format -Wno-unused-function -I core -o $(BUILD)/bench_tesspack tests/bench_tesspack.c -lm
	@echo "✅ bench-tesspack ready"
	cmd //c "$(BUILD)\bench_tesspack.exe F:\model\qwen3-4b-moe-q4_k_m.gguf F:\model\qwen3moe.tesspack 3"
