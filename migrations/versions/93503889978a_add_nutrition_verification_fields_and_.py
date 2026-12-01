"""Add nutrition verification fields and audit history

Revision ID: 93503889978a
Revises: 40ff326bbc6d
Create Date: 2026-12-01 17:47:52.138909

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '93503889978a'
down_revision = '40ff326bbc6d'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'nutrition_verification_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=True),
        sa.Column('order_item_id', sa.Integer(), nullable=True),
        sa.Column('previous_status', sa.String(length=20), nullable=True),
        sa.Column('new_status', sa.String(length=20), nullable=False),
        sa.Column('changed_by', sa.String(length=120), nullable=False),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('recipe_hash', sa.String(length=64), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['order_item_id'], ['order_items.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('nutrition_verification_history', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_nutrition_verification_history_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_nutrition_verification_history_new_status'), ['new_status'], unique=False)
        batch_op.create_index(batch_op.f('ix_nutrition_verification_history_order_item_id'), ['order_item_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_nutrition_verification_history_product_id'), ['product_id'], unique=False)

    with op.batch_alter_table('order_items', schema=None) as batch_op:
        batch_op.add_column(sa.Column('nutrition_status', sa.String(length=20), server_default='NOT_AVAILABLE', nullable=False))
        batch_op.add_column(sa.Column('calories_per_serving', sa.Numeric(precision=8, scale=2), nullable=True))
        batch_op.add_column(sa.Column('sugar_g_per_serving', sa.Numeric(precision=8, scale=2), nullable=True))
        batch_op.add_column(sa.Column('protein_g_per_serving', sa.Numeric(precision=8, scale=2), nullable=True))
        batch_op.add_column(sa.Column('fat_g_per_serving', sa.Numeric(precision=8, scale=2), nullable=True))
        batch_op.add_column(sa.Column('nutrition_verified_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('nutrition_notes', sa.Text(), nullable=True))
        batch_op.create_index(batch_op.f('ix_order_items_nutrition_status'), ['nutrition_status'], unique=False)

    with op.batch_alter_table('products', schema=None) as batch_op:
        batch_op.add_column(sa.Column('nutrition_status', sa.String(length=20), server_default='NOT_AVAILABLE', nullable=False))
        batch_op.add_column(sa.Column('recipe_ingredients_json', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('servings_count', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('serving_size_label', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('calories_per_serving', sa.Numeric(precision=8, scale=2), nullable=True))
        batch_op.add_column(sa.Column('sugar_g_per_serving', sa.Numeric(precision=8, scale=2), nullable=True))
        batch_op.add_column(sa.Column('protein_g_per_serving', sa.Numeric(precision=8, scale=2), nullable=True))
        batch_op.add_column(sa.Column('fat_g_per_serving', sa.Numeric(precision=8, scale=2), nullable=True))
        batch_op.add_column(sa.Column('recipe_hash', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('verified_recipe_hash', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('nutrition_verified_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('nutrition_verified_by', sa.String(length=120), nullable=True))
        batch_op.create_index(batch_op.f('ix_products_nutrition_status'), ['nutrition_status'], unique=False)


def downgrade():
    with op.batch_alter_table('products', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_products_nutrition_status'))
        batch_op.drop_column('nutrition_verified_by')
        batch_op.drop_column('nutrition_verified_at')
        batch_op.drop_column('verified_recipe_hash')
        batch_op.drop_column('recipe_hash')
        batch_op.drop_column('fat_g_per_serving')
        batch_op.drop_column('protein_g_per_serving')
        batch_op.drop_column('sugar_g_per_serving')
        batch_op.drop_column('calories_per_serving')
        batch_op.drop_column('serving_size_label')
        batch_op.drop_column('servings_count')
        batch_op.drop_column('recipe_ingredients_json')
        batch_op.drop_column('nutrition_status')

    with op.batch_alter_table('order_items', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_order_items_nutrition_status'))
        batch_op.drop_column('nutrition_notes')
        batch_op.drop_column('nutrition_verified_at')
        batch_op.drop_column('fat_g_per_serving')
        batch_op.drop_column('protein_g_per_serving')
        batch_op.drop_column('sugar_g_per_serving')
        batch_op.drop_column('calories_per_serving')
        batch_op.drop_column('nutrition_status')

    with op.batch_alter_table('nutrition_verification_history', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_nutrition_verification_history_product_id'))
        batch_op.drop_index(batch_op.f('ix_nutrition_verification_history_order_item_id'))
        batch_op.drop_index(batch_op.f('ix_nutrition_verification_history_new_status'))
        batch_op.drop_index(batch_op.f('ix_nutrition_verification_history_created_at'))

    op.drop_table('nutrition_verification_history')
