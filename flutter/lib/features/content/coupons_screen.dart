/// 领券中心页（营销展示 + 领取，不涉及投注金额，仅供学习研究）。
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/content_models.dart';
import 'content_widgets.dart';

final couponsProvider =
    AsyncNotifierProvider<CouponsNotifier, List<CouponItem>>(CouponsNotifier.new);

class CouponsNotifier extends AsyncNotifier<List<CouponItem>> {
  @override
  Future<List<CouponItem>> build() async {
    final repo = ref.watch(contentRepositoryProvider);
    return (await AsyncValue.guard(() => repo.coupons())).value ??
        const <CouponItem>[];
  }

  Future<void> claim(int couponId) async {
    state = const AsyncLoading();
    state = await AsyncValue.guard(() async {
      final repo = ref.read(contentRepositoryProvider);
      await repo.claimCoupon(couponId);
      return await repo.coupons();
    });
  }
}

class CouponsScreen extends ConsumerWidget {
  const CouponsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(couponsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('领券中心')),
      body: Column(
        children: [
          const ComplianceBar(text: '优惠券仅供营销展示，不涉及投注金额'),
          Expanded(
            child: async.when(
              data: (items) {
                if (items.isEmpty) {
                  return const ContentStatePane.empty('暂无可领优惠券');
                }
                return ListView.separated(
                  padding: const EdgeInsets.all(12),
                  itemCount: items.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 12),
                  itemBuilder: (_, i) => _CouponCard(items[i], ref),
                );
              },
              error: (e, _) => ContentStatePane.error('加载失败：$e'),
              loading: () => const ContentSkeleton(lines: 4),
            ),
          ),
        ],
      ),
    );
  }
}

class _CouponCard extends ConsumerWidget {
  const _CouponCard(this.item, this.ref);
  final CouponItem item;
  final WidgetRef ref;

  @override
  Widget build(BuildContext context, WidgetRef widgetRef) {
    final claimed = item.claimed;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Row(
          children: [
            Container(
              width: 64,
              height: 64,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: AppColors.gold.withValues(alpha: 0.15),
                borderRadius: BorderRadius.circular(10),
              ),
              child: Text(
                item.discountType == 'percent'
                    ? '${item.discountValue.toStringAsFixed(0)}折'
                    : '¥${item.discountValue.toStringAsFixed(0)}',
                style: const TextStyle(
                    color: AppColors.gold,
                    fontSize: 16,
                    fontWeight: FontWeight.w700),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(item.title,
                      style: const TextStyle(fontWeight: FontWeight.w600)),
                  if (item.description != null)
                    Text(item.description!,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                            color: AppColors.textMuted, fontSize: 12)),
                  if (item.minAmount > 0)
                    Text('满 ¥${item.minAmount.toStringAsFixed(0)} 可用',
                        style: const TextStyle(
                            color: AppColors.textMuted, fontSize: 11)),
                ],
              ),
            ),
            const SizedBox(width: 8),
            OutlinedButton(
              onPressed: claimed
                  ? null
                  : () {
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                            content: Text(claimed ? '已领取' : '领取成功，仅供展示')),
                      );
                      widgetRef
                          .read(couponsProvider.notifier)
                          .claim(item.id ?? 0);
                    },
              child: Text(claimed ? '已领取' : '领取'),
            ),
          ],
        ),
      ),
    );
  }
}
