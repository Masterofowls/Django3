from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.utils import timezone
from .models import Product, Category, Order, OrderItem, PickupPoint
from .forms import LoginForm, RegisterForm, ProductForm, OrderStatusForm, CheckoutForm
import random
import string


def is_staff(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


# ─── Главная страница ────────────────────────────────────────────────────────

def index(request):
    featured = Product.objects.filter(stock__gt=0).order_by('-discount')[:8]
    categories = Category.objects.all()
    return render(request, 'shop/index.html', {'featured': featured, 'categories': categories})


# ─── Список товаров ──────────────────────────────────────────────────────────

def product_list(request):
    products = Product.objects.all()
    categories = Category.objects.all()
    category_id = request.GET.get('category')
    search = request.GET.get('search', '')
    if category_id:
        products = products.filter(category_id=category_id)
    if search:
        products = products.filter(name__icontains=search)
    return render(request, 'shop/product_list.html', {
        'products': products,
        'categories': categories,
        'selected_category': category_id,
        'search': search,
    })


# ─── Карточка товара ─────────────────────────────────────────────────────────

def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    return render(request, 'shop/product_detail.html', {'product': product})


# ─── Корзина ─────────────────────────────────────────────────────────────────

def cart_view(request):
    cart = request.session.get('cart', {})
    items = []
    total = 0
    for product_id, qty in cart.items():
        try:
            product = Product.objects.get(pk=product_id)
            subtotal = product.discounted_price * qty
            total += subtotal
            items.append({'product': product, 'quantity': qty, 'subtotal': subtotal})
        except Product.DoesNotExist:
            pass
    return render(request, 'shop/cart.html', {'items': items, 'total': total})


def add_to_cart(request, pk):
    cart = request.session.get('cart', {})
    key = str(pk)
    cart[key] = cart.get(key, 0) + 1
    request.session['cart'] = cart
    messages.success(request, 'Товар добавлен в корзину.')
    return redirect(request.META.get('HTTP_REFERER', 'product_list'))


def remove_from_cart(request, pk):
    cart = request.session.get('cart', {})
    cart.pop(str(pk), None)
    request.session['cart'] = cart
    return redirect('cart')


def update_cart(request, pk):
    qty = int(request.POST.get('quantity', 1))
    cart = request.session.get('cart', {})
    if qty > 0:
        cart[str(pk)] = qty
    else:
        cart.pop(str(pk), None)
    request.session['cart'] = cart
    return redirect('cart')


# ─── Оформление заказа ───────────────────────────────────────────────────────

@login_required
def checkout(request):
    cart = request.session.get('cart', {})
    if not cart:
        messages.warning(request, 'Ваша корзина пуста.')
        return redirect('cart')
    form = CheckoutForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        last_order = Order.objects.order_by('-order_number').first()
        order_number = (last_order.order_number + 1) if last_order else 1
        pickup_code = ''.join(random.choices(string.digits, k=4))
        order = Order.objects.create(
            order_number=order_number,
            user=request.user,
            pickup_point=form.cleaned_data['pickup_point'],
            order_date=timezone.now().date(),
            pickup_code=pickup_code,
            status='new',
        )
        for product_id, qty in cart.items():
            try:
                product = Product.objects.get(pk=product_id)
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    quantity=qty,
                    price=product.discounted_price,
                )
            except Product.DoesNotExist:
                pass
        request.session['cart'] = {}
        messages.success(request, f'Заказ №{order_number} оформлен! Код получения: {pickup_code}')
        return redirect('order_detail', pk=order.pk)
    items = []
    total = 0
    for product_id, qty in cart.items():
        try:
            product = Product.objects.get(pk=product_id)
            subtotal = product.discounted_price * qty
            total += subtotal
            items.append({'product': product, 'quantity': qty, 'subtotal': subtotal})
        except Product.DoesNotExist:
            pass
    return render(request, 'shop/checkout.html', {'form': form, 'items': items, 'total': total})


# ─── Мои заказы ──────────────────────────────────────────────────────────────

@login_required
def order_list(request):
    if is_staff(request.user):
        orders = Order.objects.all().order_by('-order_number')
    else:
        orders = Order.objects.filter(user=request.user).order_by('-order_number')
    return render(request, 'shop/order_list.html', {'orders': orders})


@login_required
def order_detail(request, pk):
    if is_staff(request.user):
        order = get_object_or_404(Order, pk=pk)
    else:
        order = get_object_or_404(Order, pk=pk, user=request.user)
    return render(request, 'shop/order_detail.html', {'order': order})


# ─── Управление заказами (для персонала) ─────────────────────────────────────

@user_passes_test(is_staff)
def order_edit(request, pk):
    order = get_object_or_404(Order, pk=pk)
    form = OrderStatusForm(request.POST or None, instance=order)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Заказ обновлён.')
        return redirect('order_detail', pk=pk)
    return render(request, 'shop/order_form.html', {'form': form, 'order': order})


@user_passes_test(is_staff)
def order_delete(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if request.method == 'POST':
        order.delete()
        messages.success(request, 'Заказ удалён.')
        return redirect('order_list')
    return render(request, 'shop/confirm_delete.html', {'object': order, 'type': 'заказ'})


# ─── CRUD Товаров (для персонала) ────────────────────────────────────────────

@user_passes_test(is_staff)
def product_create(request):
    form = ProductForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Товар добавлен.')
        return redirect('product_list')
    return render(request, 'shop/product_form.html', {'form': form, 'action': 'Добавить товар'})


@user_passes_test(is_staff)
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Товар обновлён.')
        return redirect('product_detail', pk=pk)
    return render(request, 'shop/product_form.html', {'form': form, 'action': 'Редактировать товар', 'product': product})


@user_passes_test(is_staff)
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        product.delete()
        messages.success(request, 'Товар удалён.')
        return redirect('product_list')
    return render(request, 'shop/confirm_delete.html', {'object': product, 'type': 'товар'})


# ─── Авторизация ─────────────────────────────────────────────────────────────

def login_view(request):
    if request.user.is_authenticated:
        return redirect('index')
    form = LoginForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        login(request, user)
        return redirect(request.GET.get('next', 'index'))
    return render(request, 'shop/login.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('index')


def register_view(request):
    if request.user.is_authenticated:
        return redirect('index')
    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f'Добро пожаловать, {user.first_name or user.username}!')
        return redirect('index')
    return render(request, 'shop/register.html', {'form': form})
