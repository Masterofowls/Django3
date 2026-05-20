import csv
from datetime import datetime
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from shop.models import (
    Category, Supplier, Manufacturer, Product,
    PickupPoint, Order, OrderItem, UserProfile
)

BASE = Path(settings.BASE_DIR) / 'import'


class Command(BaseCommand):
    help = 'Импорт данных из CSV-файлов'

    def handle(self, *args, **kwargs):
        self._import_pickup_points()
        self._import_products()
        self._import_users()
        self._import_orders()
        self.stdout.write(self.style.SUCCESS(
            f'Импорт завершён успешно! '
            f'Пунктов выдачи: {PickupPoint.objects.count()} | '
            f'Товаров: {Product.objects.count()} | '
            f'Пользователей: {User.objects.count()} | '
            f'Заказов: {Order.objects.count()}'
        ))

    def _import_pickup_points(self):
        self.stdout.write('Импорт пунктов выдачи...')
        with open(BASE / 'Пункты выдачи_import.csv', encoding='utf-8-sig') as f:
            reader = csv.reader(f)
            for i, row in enumerate(reader, start=1):
                if row:
                    address = row[0].strip().strip('"')
                    pp, created = PickupPoint.objects.get_or_create(id=i, defaults={'address': address})
                    if not created:
                        pp.address = address
                        pp.save()

    def _import_products(self):
        self.stdout.write('Импорт товаров...')
        with open(BASE / 'Tovar.csv', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                category, _ = Category.objects.get_or_create(name=row['Категория товара'].strip())
                supplier, _ = Supplier.objects.get_or_create(name=row['Поставщик'].strip())
                manufacturer, _ = Manufacturer.objects.get_or_create(name=row['Производитель'].strip())
                photo = row.get('Фото', '').strip()
                image_field = f'products/{photo}' if photo else ''
                product, created = Product.objects.update_or_create(
                    article=row['Артикул'].strip(),
                    defaults={
                        'name': row['Наименование товара'].strip(),
                        'unit': row['Единица измерения'].strip(),
                        'price': float(row['Цена']),
                        'supplier': supplier,
                        'manufacturer': manufacturer,
                        'category': category,
                        'discount': float(row['Действующая скидка'] or 0),
                        'stock': int(row['Кол-во на складе'] or 0),
                        'description': row['Описание товара'].strip(),
                        'image': image_field,
                    }
                )

    def _import_users(self):
        self.stdout.write('Импорт пользователей...')
        role_map = {
            'Администратор': 'admin',
            'Менеджер': 'manager',
            'Клиент': 'client',
        }
        with open(BASE / 'user_import.csv', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                role_str = row['Роль сотрудника'].strip()
                full_name = row['ФИО'].strip()
                username = row['Логин'].strip()
                password = row['Пароль'].strip()
                role = role_map.get(role_str, 'client')

                parts = full_name.split()
                last_name = parts[0] if parts else ''
                first_name = parts[1] if len(parts) > 1 else ''

                user, created = User.objects.get_or_create(
                    username=username,
                    defaults={
                        'first_name': first_name,
                        'last_name': last_name,
                        'email': username,
                        'is_staff': role in ('admin', 'manager'),
                        'is_superuser': role == 'admin',
                    }
                )
                if created:
                    user.set_password(password)
                    user.save()
                UserProfile.objects.update_or_create(
                    user=user,
                    defaults={'role': role}
                )

    def _parse_date(self, s):
        s = s.strip()
        for fmt in ('%m/%d/%Y', '%d.%m.%Y', '%Y-%m-%d'):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        return None

    def _import_orders(self):
        self.stdout.write('Импорт заказов...')
        status_map = {
            'Новый': 'new',
            'В обработке': 'processing',
            'Отправлен': 'shipped',
            'Завершен': 'completed',
            'Отменён': 'cancelled',
        }
        with open(BASE / 'Заказ_import.csv', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                full_name = row['ФИО авторизированного клиента'].strip()
                parts = full_name.split()
                last_name = parts[0] if parts else ''
                user = User.objects.filter(last_name=last_name).first()
                if not user:
                    user = User.objects.filter(is_staff=True).first()

                pickup_id = row['Адрес пункта выдачи'].strip()
                try:
                    pickup_point = PickupPoint.objects.get(id=int(pickup_id))
                except (PickupPoint.DoesNotExist, ValueError):
                    pickup_point = None

                order_date = self._parse_date(row['Дата заказа']) or datetime.today().date()
                delivery_date = self._parse_date(row['Дата доставки'])
                status = status_map.get(row['Статус заказа'].strip(), 'new')

                order, _ = Order.objects.update_or_create(
                    order_number=int(row['Номер заказа']),
                    defaults={
                        'user': user,
                        'pickup_point': pickup_point,
                        'order_date': order_date,
                        'delivery_date': delivery_date,
                        'pickup_code': row['Код для получения'].strip(),
                        'status': status,
                    }
                )

                # Парсим товары: "А112Т4, 2, F635R4, 2"
                order.items.all().delete()
                items_raw = row['Артикул заказа'].strip().strip('"')
                parts_list = [x.strip() for x in items_raw.split(',')]
                i = 0
                while i < len(parts_list) - 1:
                    article = parts_list[i]
                    try:
                        qty = int(parts_list[i + 1])
                    except (ValueError, IndexError):
                        qty = 1
                    try:
                        product = Product.objects.get(article=article)
                        OrderItem.objects.create(
                            order=order,
                            product=product,
                            quantity=qty,
                            price=product.discounted_price,
                        )
                    except Product.DoesNotExist:
                        pass
                    i += 2
