"""add location ratings comments and favorites

Revision ID: 45590543c0ac
Revises: b08b6983f7b6
Create Date: 2026-12-25 16:49:22.444202

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '45590543c0ac'
down_revision = 'b08b6983f7b6'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('favorite_locations',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('location_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['location_id'], ['fishing_locations.id'], name=op.f('fk_favorite_locations_location_id_fishing_locations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_favorite_locations_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'location_id', name=op.f('pk_favorite_locations'))
    )
    op.create_index(op.f('ix_favorite_locations_location_id'), 'favorite_locations', ['location_id'])

    op.create_table('location_comments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('location_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.Text(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('image_url', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("content ~ '[^[:space:]]'", name=op.f('ck_location_comments_content_not_blank')),
        sa.CheckConstraint("title ~ '[^[:space:]]'", name=op.f('ck_location_comments_title_not_blank')),
        sa.ForeignKeyConstraint(['location_id'], ['fishing_locations.id'], name=op.f('fk_location_comments_location_id_fishing_locations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_location_comments_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_location_comments'))
    )
    op.create_index('ix_location_comments_location_created_at', 'location_comments', ['location_id', 'created_at'])
    op.create_index(op.f('ix_location_comments_user_id'), 'location_comments', ['user_id'])

    op.create_table('location_ratings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('location_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('score', sa.SmallInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('score BETWEEN 1 AND 5', name=op.f('ck_location_ratings_score_range')),
        sa.ForeignKeyConstraint(['location_id'], ['fishing_locations.id'], name=op.f('fk_location_ratings_location_id_fishing_locations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_location_ratings_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_location_ratings')),
        sa.UniqueConstraint('location_id', 'user_id', name='uq_location_ratings_location_user')
    )
    op.create_index(op.f('ix_location_ratings_user_id'), 'location_ratings', ['user_id'])


def downgrade():
    # PostgreSQL drops each table's own indexes and constraints with it.
    op.drop_table('location_ratings')
    op.drop_table('location_comments')
    op.drop_table('favorite_locations')
