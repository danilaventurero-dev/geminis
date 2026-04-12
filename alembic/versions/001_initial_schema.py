"""Initial schema - all tables

Revision ID: 001
Revises: 
Create Date: 2026-04-11

This migration creates ALL tables for the sports betting system:
- Base tables (leagues, matches, etc.) from ORM models
- Canonical identity tables (canonical_leagues, canonical_teams, etc.)
- Workflow tables (odds_data, performance_metrics, workflow_logs)
- Lifecycle tables (league_health_evaluations)
- Tracking tables (match_readiness, rejected_picks)
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # =========================================================================
    # BASE TABLES (from ORM models)
    # =========================================================================

    # ── leagues ──────────────────────────────────────────────────────────────
    op.create_table(
        'leagues',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('external_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('country', sa.String(100), nullable=False),
        sa.Column('season', sa.Integer(), nullable=False),
        sa.Column('league_type', sa.String(10), nullable=True),
        sa.Column('team_type', sa.String(20), nullable=True),
        sa.Column('competition_type', sa.String(30), nullable=True),
        sa.Column('importance', sa.String(10), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_leagues_external_id', 'leagues', ['external_id'])
    op.create_index('idx_leagues_country', 'leagues', ['country'])
    op.create_index('idx_leagues_season', 'leagues', ['season'])
    op.create_unique_constraint('uq_league_external_season', 'leagues', ['external_id', 'season'])

    # ── matches ───────────────────────────────────────────────────────────
    op.create_table(
        'matches',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('external_id', sa.Integer(), unique=True, nullable=False),
        sa.Column('league_id', UUID(as_uuid=True), sa.ForeignKey('leagues.id', ondelete='CASCADE'), nullable=False),
        sa.Column('league_name', sa.String(255), nullable=False),
        sa.Column('fecha', sa.DateTime(timezone=True), nullable=False),
        sa.Column('home_team', sa.String(255), nullable=False),
        sa.Column('away_team', sa.String(255), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('round', sa.Integer(), nullable=True),
        sa.Column('home_goals', sa.Integer(), nullable=True),
        sa.Column('away_goals', sa.Integer(), nullable=True),
        sa.Column('home_xg', sa.Numeric(4, 2), nullable=True),
        sa.Column('away_xg', sa.Numeric(4, 2), nullable=True),
        sa.Column('home_lambda', sa.Float(), nullable=True),
        sa.Column('away_lambda', sa.Float(), nullable=True),
        sa.Column('lambda_model_version', sa.String(20), nullable=True),
        sa.Column('lambda_season_weight', sa.Float(), nullable=True),
        sa.Column('lambda_recent_weight', sa.Float(), nullable=True),
        sa.Column('odds_over_25', sa.Numeric(6, 2), nullable=True),
        sa.Column('odds_under_25', sa.Numeric(6, 2), nullable=True),
        sa.Column('odds_timestamp', sa.DateTime(timezone=True), nullable=True),
        sa.Column('goal_line', sa.Numeric(3, 1), nullable=True, server_default='2.5'),
        sa.Column('canonical_league_id', UUID(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_matches_external_id', 'matches', ['external_id'])
    op.create_index('idx_matches_league_id', 'matches', ['league_id'])
    op.create_index('idx_matches_fecha', 'matches', ['fecha'])
    op.create_index('idx_matches_status', 'matches', ['status'])
    op.create_index('idx_matches_home_team', 'matches', ['home_team'])
    op.create_index('idx_matches_away_team', 'matches', ['away_team'])
    op.create_index('idx_matches_round', 'matches', ['round'])
    op.create_index('idx_matches_canonical_league', 'matches', ['canonical_league_id'])

    # ── match_simulations ──────────────────────────────────────────────────
    op.create_table(
        'match_simulations',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('match_id', UUID(as_uuid=True), sa.ForeignKey('matches.id', ondelete='CASCADE'), unique=True, nullable=False),
        sa.Column('expected_home_goals', sa.Numeric(4, 2), nullable=False),
        sa.Column('expected_away_goals', sa.Numeric(4, 2), nullable=False),
        sa.Column('prob_home_win', sa.Numeric(6, 4), nullable=False),
        sa.Column('prob_draw', sa.Numeric(6, 4), nullable=False),
        sa.Column('prob_away_win', sa.Numeric(6, 4), nullable=False),
        sa.Column('prob_over_25', sa.Numeric(6, 4), nullable=False),
        sa.Column('prob_under_25', sa.Numeric(6, 4), nullable=False),
        sa.Column('prob_btts_yes', sa.Numeric(6, 4), nullable=False),
        sa.Column('prob_btts_no', sa.Numeric(6, 4), nullable=False),
        sa.Column('score_matrix_json', JSONB(), nullable=False),
        sa.Column('simulation_timestamp', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_match_simulations_match_id', 'match_simulations', ['match_id'])
    op.create_index('idx_match_simulations_timestamp', 'match_simulations', ['simulation_timestamp'])
    op.check_constraint(
        'ck_1x2_probs_sum',
        'match_simulations',
        'ABS((prob_home_win + prob_draw + prob_away_win) - 1.0) < 0.01'
    )
    op.check_constraint(
        'ck_ou_probs_sum',
        'match_simulations',
        'ABS((prob_over_25 + prob_under_25) - 1.0) < 0.01'
    )
    op.check_constraint(
        'ck_btts_probs_sum',
        'match_simulations',
        'ABS((prob_btts_yes + prob_btts_no) - 1.0) < 0.01'
    )

    # ── match_predictions ─────────────────────────────────────────────────
    op.create_table(
        'match_predictions',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('match_id', UUID(as_uuid=True), sa.ForeignKey('matches.id', ondelete='CASCADE'), nullable=False),
        sa.Column('home_team', sa.String(255), nullable=False),
        sa.Column('away_team', sa.String(255), nullable=False),
        sa.Column('league_name', sa.String(255), nullable=False),
        sa.Column('match_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expected_home_goals', sa.Numeric(4, 2), nullable=False),
        sa.Column('expected_away_goals', sa.Numeric(4, 2), nullable=False),
        sa.Column('model_prob_over_25', sa.Numeric(6, 4), nullable=False),
        sa.Column('model_prob_under_25', sa.Numeric(6, 4), nullable=False),
        sa.Column('goal_line', sa.Numeric(3, 1), nullable=False),
        sa.Column('market_odds_over_25', sa.Numeric(6, 2), nullable=False),
        sa.Column('market_odds_under_25', sa.Numeric(6, 2), nullable=False),
        sa.Column('implied_prob_over_25', sa.Numeric(6, 4), nullable=False),
        sa.Column('implied_prob_under_25', sa.Numeric(6, 4), nullable=False),
        sa.Column('bookmaker', sa.String(100), nullable=False),
        sa.Column('edge_over', sa.Numeric(6, 4), nullable=False),
        sa.Column('edge_under', sa.Numeric(6, 4), nullable=False),
        sa.Column('closing_odds_over_25', sa.Numeric(6, 2), nullable=True),
        sa.Column('closing_odds_under_25', sa.Numeric(6, 2), nullable=True),
        sa.Column('clv_over', sa.Numeric(6, 4), nullable=True),
        sa.Column('clv_under', sa.Numeric(6, 4), nullable=True),
        sa.Column('actual_home_goals', sa.Integer(), nullable=True),
        sa.Column('actual_away_goals', sa.Integer(), nullable=True),
        sa.Column('actual_total_goals', sa.Integer(), nullable=True),
        sa.Column('actual_over_25', sa.String(10), nullable=True),
        sa.Column('predicted_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('odds_timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('result_updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_match_predictions_match_id', 'match_predictions', ['match_id'])
    op.create_index('idx_match_predictions_match_date', 'match_predictions', ['match_date'])
    op.create_index('idx_match_predictions_predicted_at', 'match_predictions', ['predicted_at'])
    op.create_index('idx_match_predictions_edge_over', 'match_predictions', ['edge_over'])
    op.create_index('idx_match_predictions_edge_under', 'match_predictions', ['edge_under'])

    # ── value_bets ────────────────────────────────────────────────────────
    op.create_table(
        'value_bets',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('match_id', UUID(as_uuid=True), sa.ForeignKey('matches.id', ondelete='CASCADE'), nullable=False),
        sa.Column('home_team', sa.String(255), nullable=False),
        sa.Column('away_team', sa.String(255), nullable=False),
        sa.Column('match_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('market_type', sa.String(50), nullable=False),
        sa.Column('bet_type', sa.String(20), nullable=False),
        sa.Column('goal_line', sa.Numeric(3, 1), nullable=True),
        sa.Column('expected_home_goals', sa.Numeric(4, 2), nullable=False),
        sa.Column('expected_away_goals', sa.Numeric(4, 2), nullable=False),
        sa.Column('model_probability', sa.Numeric(6, 4), nullable=False),
        sa.Column('confidence', sa.Numeric(6, 4), nullable=False),
        sa.Column('market_odds', sa.Numeric(6, 2), nullable=False),
        sa.Column('implied_probability', sa.Numeric(6, 4), nullable=False),
        sa.Column('bookmaker', sa.String(100), nullable=False),
        sa.Column('edge', sa.Numeric(6, 4), nullable=False),
        sa.Column('expected_value', sa.Numeric(8, 4), nullable=False),
        sa.Column('recommended_stake', sa.Integer(), nullable=False),
        sa.Column('actual_result', sa.String(20), nullable=True),
        sa.Column('actual_home_goals', sa.Integer(), nullable=True),
        sa.Column('actual_away_goals', sa.Integer(), nullable=True),
        sa.Column('profit_loss', sa.Numeric(8, 2), nullable=True),
        sa.Column('closing_odds', sa.Numeric(6, 2), nullable=True),
        sa.Column('closing_line_value', sa.Numeric(6, 4), nullable=True),
        sa.Column('detected_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('odds_timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('result_updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_value_bets_match_id', 'value_bets', ['match_id'])
    op.create_index('idx_value_bets_match_date', 'value_bets', ['match_date'])
    op.create_index('idx_value_bets_market_type', 'value_bets', ['market_type'])
    op.create_index('idx_value_bets_edge', 'value_bets', ['edge'])
    op.create_index('idx_value_bets_result', 'value_bets', ['actual_result'])
    op.create_index('idx_value_bets_detected_at', 'value_bets', ['detected_at'])
    op.check_constraint('ck_edge_positive', 'value_bets', 'edge >= 0')
    op.check_constraint('ck_stake_range', 'value_bets', 'recommended_stake >= 0 AND recommended_stake <= 3')

    # =========================================================================
    # CANONICAL IDENTITY TABLES
    # =========================================================================

    # ── canonical_leagues ─────────────────────────────────────────────────
    op.create_table(
        'canonical_leagues',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('slug', sa.String(100), nullable=False, unique=True),
        sa.Column('display_name', sa.String(255), nullable=False),
        sa.Column('country', sa.String(100), nullable=False),
        sa.Column('season_type', sa.String(20), nullable=False),
        sa.Column('current_season', sa.Integer(), nullable=False),
        sa.Column('provider_current_season', sa.Integer(), nullable=True),
        sa.Column('season_last_checked_at', sa.DateTime(), nullable=True),
        sa.Column('competition_type', sa.String(30), nullable=True),
        sa.Column('team_type', sa.String(20), nullable=True),
        sa.Column('importance', sa.String(10), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_canonical_leagues_slug', 'canonical_leagues', ['slug'])
    op.create_index('idx_canonical_leagues_active', 'canonical_leagues', ['is_active'])

    # ── league_source_mappings ─────────────────────────────────────────────
    op.create_table(
        'league_source_mappings',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('canonical_league_id', UUID(as_uuid=True), sa.ForeignKey('canonical_leagues.id'), nullable=False),
        sa.Column('source', sa.String(50), nullable=False),
        sa.Column('external_id', sa.Integer(), nullable=False),
        sa.Column('season', sa.Integer(), nullable=False),
        sa.Column('provider_league_name', sa.String(255), nullable=False),
        sa.Column('last_reconciled_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_lsm_canonical', 'league_source_mappings', ['canonical_league_id'])
    op.create_index('idx_lsm_source_ext', 'league_source_mappings', ['source', 'external_id'])
    op.create_unique_constraint('uq_lsm_source_ext_season', 'league_source_mappings', ['source', 'external_id', 'season'])

    # ── league_aliases ─────────────────────────────────────────────────────
    op.create_table(
        'league_aliases',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('canonical_league_id', UUID(as_uuid=True), sa.ForeignKey('canonical_leagues.id'), nullable=False),
        sa.Column('alias_name', sa.String(255), nullable=False, unique=True),
        sa.Column('source', sa.String(50), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_league_aliases_canonical', 'league_aliases', ['canonical_league_id'])

    # ── canonical_teams ───────────────────────────────────────────────────
    op.create_table(
        'canonical_teams',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('slug', sa.String(150), nullable=False, unique=True),
        sa.Column('display_name', sa.String(255), nullable=False),
        sa.Column('country', sa.String(100), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_canonical_teams_slug', 'canonical_teams', ['slug'])
    op.create_index('idx_canonical_teams_country', 'canonical_teams', ['country'])

    # ── team_source_mappings ────────────────────────────────────────────────
    op.create_table(
        'team_source_mappings',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('canonical_team_id', UUID(as_uuid=True), sa.ForeignKey('canonical_teams.id'), nullable=False),
        sa.Column('source', sa.String(50), nullable=False),
        sa.Column('external_id', sa.String(50), nullable=False),
        sa.Column('season', sa.Integer(), nullable=False),
        sa.Column('provider_team_name', sa.String(255), nullable=False),
        sa.Column('provider_team_name_normalized', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_tsm_canonical', 'team_source_mappings', ['canonical_team_id'])
    op.create_index('idx_tsm_source_ext', 'team_source_mappings', ['source', 'external_id'])
    op.create_index('idx_tsm_normalized', 'team_source_mappings', ['provider_team_name_normalized'])
    op.create_unique_constraint('uq_tsm_source_ext_season', 'team_source_mappings', ['source', 'external_id', 'season'])

    # ── team_aliases ──────────────────────────────────────────────────────
    op.create_table(
        'team_aliases',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('canonical_team_id', UUID(as_uuid=True), sa.ForeignKey('canonical_teams.id'), nullable=False),
        sa.Column('alias_name', sa.String(255), nullable=False),
        sa.Column('alias_name_normalized', sa.String(255), nullable=False),
        sa.Column('source', sa.String(50), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_team_aliases_canonical', 'team_aliases', ['canonical_team_id'])
    op.create_index('idx_team_aliases_normalized', 'team_aliases', ['alias_name_normalized'])

    # =========================================================================
    # WORKFLOW TABLES
    # =========================================================================

    # ── odds_data ──────────────────────────────────────────────────────────
    op.create_table(
        'odds_data',
        sa.Column('odds_id', sa.Integer(), primary_key=True, server_default=sa.text('NEXTVAL(\'odds_data_odds_id_seq\')')),
        sa.Column('match_id', UUID(as_uuid=True), sa.ForeignKey('matches.id', ondelete='CASCADE'), nullable=False),
        sa.Column('goal_line', sa.Numeric(3, 1), nullable=False),
        sa.Column('odds_type', sa.String(10), nullable=False),
        sa.Column('over_odds', sa.Numeric(6, 2), nullable=False),
        sa.Column('under_odds', sa.Numeric(6, 2), nullable=False),
        sa.Column('bookmaker', sa.String(100), nullable=True),
        sa.Column('fetched_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    )
    op.create_index('idx_odds_data_match_id', 'odds_data', ['match_id'])
    op.create_index('idx_odds_data_fetched_at', 'odds_data', ['fetched_at'])
    op.create_unique_constraint('uq_odds_data_match_goal_type', 'odds_data', ['match_id', 'goal_line', 'odds_type'])

    # ── performance_metrics ───────────────────────────────────────────────
    op.create_table(
        'performance_metrics',
        sa.Column('metric_id', sa.Integer(), primary_key=True, server_default=sa.text('NEXTVAL(\'performance_metrics_metric_id_seq\')')),
        sa.Column('metric_date', sa.Date(), nullable=False),
        sa.Column('total_bets', sa.Integer(), nullable=False),
        sa.Column('total_stake', sa.Numeric(10, 2), nullable=False),
        sa.Column('total_profit', sa.Numeric(10, 2), nullable=False),
        sa.Column('roi', sa.Numeric(6, 2), nullable=False),
        sa.Column('yield_pct', sa.Numeric(6, 2), nullable=False),
        sa.Column('avg_clv', sa.Numeric(6, 2), nullable=True),
        sa.Column('calibration_score', sa.Numeric(5, 4), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    )

    # ── workflow_logs ──────────────────────────────────────────────────────
    op.create_table(
        'workflow_logs',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('workflow_name', sa.String(100), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('duration_seconds', sa.Integer(), nullable=True),
        sa.Column('matches_processed', sa.Integer(), nullable=True),
        sa.Column('picks_generated', sa.Integer(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
    )
    op.create_index('idx_workflow_logs_name', 'workflow_logs', ['workflow_name'])
    op.create_index('idx_workflow_logs_status', 'workflow_logs', ['status'])
    op.create_index('idx_workflow_logs_started', 'workflow_logs', ['started_at'])

    # =========================================================================
    # TRACKING TABLES
    # =========================================================================

    # ── match_readiness ────────────────────────────────────────────────────
    op.create_table(
        'match_readiness',
        sa.Column('id', sa.Integer(), primary_key=True, server_default=sa.text('NEXTVAL(\'match_readiness_id_seq\')')),
        sa.Column('match_id', UUID(as_uuid=True), sa.ForeignKey('matches.id'), nullable=False),
        sa.Column('check_date', sa.Date(), nullable=False),
        sa.Column('is_ready', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('has_team_ids', sa.Boolean(), server_default='false'),
        sa.Column('has_league_mapping', sa.Boolean(), server_default='false'),
        sa.Column('has_league_context', sa.Boolean(), server_default='false'),
        sa.Column('has_sufficient_history', sa.Boolean(), server_default='false'),
        sa.Column('home_ft_count', sa.Integer(), server_default='0'),
        sa.Column('away_ft_count', sa.Integer(), server_default='0'),
        sa.Column('date_is_current', sa.Boolean(), server_default='false'),
        sa.Column('auto_fixes', sa.ARRAY(sa.String()), nullable=True),
        sa.Column('issues', sa.ARRAY(sa.String()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    )
    op.create_index('idx_readiness_date', 'match_readiness', ['check_date'])
    op.create_index('idx_readiness_ready', 'match_readiness', ['check_date', 'is_ready'])
    op.create_unique_constraint('uq_match_readiness_match_date', 'match_readiness', ['match_id', 'check_date'])

    # ── rejected_picks ────────────────────────────────────────────────────
    op.create_table(
        'rejected_picks',
        sa.Column('id', sa.Integer(), primary_key=True, server_default=sa.text('NEXTVAL(\'rejected_picks_id_seq\')')),
        sa.Column('match_id', UUID(as_uuid=True), nullable=True),
        sa.Column('home_team', sa.String(255), nullable=True),
        sa.Column('away_team', sa.String(255), nullable=True),
        sa.Column('competition', sa.String(255), nullable=True),
        sa.Column('match_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('goal_line', sa.Numeric(3, 1), nullable=True),
        sa.Column('bet_type', sa.String(10), nullable=True),
        sa.Column('model_probability', sa.Numeric(5, 4), nullable=True),
        sa.Column('edge_raw', sa.Numeric(5, 4), nullable=True),
        sa.Column('edge_adjusted', sa.Numeric(5, 4), nullable=True),
        sa.Column('opening_odds', sa.Numeric(6, 2), nullable=True),
        sa.Column('rejection_reason', sa.String(50), nullable=True),
        sa.Column('competition_type', sa.String(30), nullable=True),
        sa.Column('team_type', sa.String(20), nullable=True),
        sa.Column('context_penalty', sa.Numeric(4, 2), nullable=True),
        sa.Column('min_edge_threshold', sa.Numeric(4, 2), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('rejected_picks')
    op.drop_table('match_readiness')
    op.drop_table('workflow_logs')
    op.drop_table('performance_metrics')
    op.drop_table('odds_data')
    op.drop_table('team_aliases')
    op.drop_table('team_source_mappings')
    op.drop_table('canonical_teams')
    op.drop_table('league_aliases')
    op.drop_table('league_source_mappings')
    op.drop_table('canonical_leagues')
    op.drop_table('value_bets')
    op.drop_table('match_predictions')
    op.drop_table('match_simulations')
    op.drop_table('matches')
    op.drop_table('leagues')
