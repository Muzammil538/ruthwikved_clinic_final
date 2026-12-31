// Colorlib Template Showcase - JavaScript functionality

document.addEventListener('DOMContentLoaded', () => {
    // Preloader
    const preloader = document.getElementById('preloader');
    if (preloader) {
        // Hide preloader after page loads
        setTimeout(() => {
            preloader.classList.add('hidden');
        }, 1000);
    }

    // Template Card Hover Effects
    document.querySelectorAll('.starter-card, .product-card').forEach(card => {
        card.addEventListener('mouseenter', () => {
            card.style.transform = 'translateY(-5px)';
        });

        card.addEventListener('mouseleave', () => {
            card.style.transform = 'translateY(0)';
        });
    });

    // Initialize Countdown timer if present
    initializeCountdown();

    // Initialize compatibility for old browsers
    polyfills();
});

// Countdown Timer
let countdownInterval;

function initializeCountdown() {
    const countdownElements = document.querySelectorAll('.countdown-timer');
    const targets = [];

    countdownElements.forEach(element => {
        const targetDate = element.getAttribute('data-target');
        if (targetDate) {
            targets.push({ element, targetDate });
        }
    });

    if (targets.length > 0) {
        startCountdown(targets);
    }
}

function startCountdown(targets) {
    let completed = 0;
    const total = targets.length;

    countdownInterval = setInterval(() => {
        targets.forEach(item => {
            const targetDate = new Date(item.targetDate).getTime();
            const now = new Date().getTime();
            const distance = targetDate - now;

            if (distance < 0) {
                item.element.innerHTML = 'EXPIRED';
                item.element.classList.add('expired');
                completed++;

                if (completed === total) {
                    clearInterval(countdownInterval);
                }
            } else {
                const days = Math.floor(distance / (1000 * 60 * 60 * 24));
                const hours = Math.floor((distance % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
                const minutes = Math.floor((distance % (1000 * 60 * 60)) / (1000 * 60));

                item.element.innerHTML = `${days}d ${hours}h ${minutes}m`;
            }
        });

        if (completed === total) {
            clearInterval(countdownInterval);
        }
    }, 1000);
}

// Mobile Menu Toggle
function toggleMobileMenu() {
    const navLinks = document.getElementById('main-nav');
    const mobileMenu = document.querySelector('.mobile-menu');

    if (navLinks) {
        navLinks.classList.toggle('active');

        if (navLinks.classList.contains('active')) {
            mobileMenu.setAttribute('aria-expanded', 'true');
        } else {
            mobileMenu.setAttribute('aria-expanded', 'false');
        }
    }
}

document.addEventListener('click', (e) => {
    const mobileMenu = document.querySelector('.mobile-menu');
    const navLinks = document.getElementById('main-nav');

    if (mobileMenu && navLinks) {
        if (e.target === mobileMenu || mobileMenu.contains(e.target)) {
            toggleMobileMenu();
        } else if (navLinks.classList.contains('active')) {
            toggleMobileMenu();
        }
    }
});

// Smooth Scroll for Anchor Links
document.querySelectorAll('a[href^="#"]').forEach(anchor => {
    anchor.addEventListener('click', function (e) {
        const href = this.getAttribute('href');

        if (href !== '#' && href.length > 1) {
            e.preventDefault();
            const target = document.querySelector(href);

            if (target) {
                target.scrollIntoView({
                    behavior: 'smooth',
                    block: 'start'
                });
            }
        }
    });
});

// Image Loading Observer
function setupImageObserver() {
    const imageObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const img = entry.target;

                if (img.dataset.src) {
                    img.src = img.dataset.src;
                    img.removeAttribute('data-src');
                    observer.unobserve(img);
                }
            }
        });
    }, {
        rootMargin: '100px 0px'
    });

    document.querySelectorAll('img[data-src]').forEach(img => {
        imageObserver.observe(img);
    });
}

// Initialize Image Lazy Loading
setupImageObserver();

// Template Loading with Loading State
document.querySelectorAll('.starter-card, .product-card').forEach(card => {
    const iframe = card.querySelector('iframe');
    if (iframe) {
        card.addEventListener('mouseenter', () => {
            iframe.style.opacity = '0.5';
        });

        card.addEventListener('mouseleave', () => {
            iframe.style.opacity = '1';
        });

        iframe.addEventListener('load', () => {
            setTimeout(() => {
                iframe.style.opacity = '1';
            }, 500);
        });
    }
});

// Add Loading indicator for iFrames
function setupIframeLoading() {
    document.querySelectorAll('iframe').forEach(iframe => {
        if (!iframe.classList.contains('loaded')) {
            iframe.style.opacity = '0.5';

            iframe.addEventListener('load', () => {
                iframe.classList.add('loaded');
                iframe.style.opacity = '1';
            });
        }
    });
}

// Run on page load
document.addEventListener('DOMContentLoaded', setupIframeLoading);

// Testimonials Carousel
let currentTestimonial = 0;

function showTestimonial(index) {
    const testimonials = document.querySelectorAll('.testimonial-item');
    if (testimonials.length === 0) return;

    testimonials.forEach((testimonial, i) => {
        testimonial.style.display = i === index ? 'block' : 'none';
    });
}

function nextTestimonial() {
    const testimonials = document.querySelectorAll('.testimonial-item');
    if (testimonials.length === 0) return;

    currentTestimonial = (currentTestimonial + 1) % testimonials.length;
    showTestimonial(currentTestimonial);
}

if (document.querySelector('.testimonial-item')) {
    showTestimonial(0);

    // Change testimonial every 5 seconds
    setInterval(nextTestimonial, 5000);
}

// Button Ripple Effect
document.querySelectorAll('.btn, .category-btn, .framework-btn').forEach(button => {
    button.addEventListener('click', function(e) {
        if (this.tagName === 'BUTTON') {
            const rect = this.getBoundingClientRect();
            const clickDot = document.createElement('span');
            clickDot.style.position = 'absolute';
            clickDot.style.left = `${e.clientX - rect.left}px`;
            clickDot.style.top = `${e.clientY - rect.top}px`;
            clickDot.style.width = '5px';
            clickDot.style.height = '5px';
            clickDot.style.background = 'rgba(255,255,255,0.5)';
            clickDot.style.borderRadius = '50%';
            clickDot.style.transform = 'translate(-50%, -50%)';
            clickDot.style.animation = 'ripple 0.6s linear';
            this.style.position = 'relative';
            this.style.overflow = 'hidden';
            this.appendChild(clickDot);

            setTimeout(() => clickDot.remove(), 600);
        }
    });
});

// Add ripple animation
const style = document.createElement('style');
style.textContent = `
    @keyframes ripple {
        to {
            transform: translate(-50%, -50%) scale(20);
            opacity: 0;
        }
    }
`;
document.head.appendChild(style);

// Add current year to footer
document.querySelectorAll('.current-year').forEach(element => {
    element.textContent = new Date().getFullYear();
});

// Initialize when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    // Add footer year
    document.querySelectorAll('.current-year').forEach(element => {
        element.textContent = new Date().getFullYear();
    });

    // Initialize trigger on mobile menu
    const mobileMenu = document.querySelector('.mobile-menu');
    if (mobileMenu) {
        mobileMenu.addEventListener('click', toggleMobileMenu);
    }
});

// Error handling for images
document.querySelectorAll('img').forEach(img => {
    img.addEventListener('error', function() {
        this.style.opacity = '0.1';
        this.classList.add('image-error');
    });
});

// Track button clicks
document.querySelectorAll('a, button').forEach(element => {
    element.addEventListener('click', function() {
        const buttonName = this.textContent.trim();
        console.log(`Button Click: ${buttonName}`);
    });
});

// Add structured data for SEO
function addStructuredData() {
    const structuredData = {
        '@context': 'https://schema.org',
        '@type': 'AyurvedicClinic',
        'name': 'Ruthwikved Clinic',
        'description': 'Integrated Ayurvedic Care with modern healthcare solutions',
        'url': window.location.href,
        'telephone': '+917981020297',
        'address': 'Divyasanathana Yoga Kendra, Hanamkonda, Warangal, Telangana'
    };

    const script = document.createElement('script');
    script.type = 'application/ld+json';
    script.text = JSON.stringify(structuredData);
    document.head.appendChild(script);
}

addStructuredData();

// Compatibility functions
function polyfills() {
    // Array.from polyfill
    if (!Array.from) {
        Array.from = (collection) => {
            if (collection === null || typeof collection === 'undefined') {
                return [];
            }

            return Array.prototype.slice.call(collection);
        };
    }

    // Element.matches polyfill
    if (!Element.prototype.matches) {
        Element.prototype.matches =
            Element.prototype.msMatchesSelector ||
            Element.prototype.webkitMatchesSelector ||
            function(selector) {
                const matches = (this.parentElement || this.document).querySelectorAll(selector);
                const index = Array.prototype.indexOf.call(matches, this);
                return index >= 0;
            };
    }

    // closest polyfill
    if (!Element.prototype.closest) {
        Element.prototype.closest = function(selector) {
            let el = this;

            while (el) {
                if (el.matches(selector)) {
                    return el;
                }

                el = el.parentElement;
            }

            return null;
        };
    }

    // IntersectionObserver polyfill (simplified version)
    if (!window.IntersectionObserver) {
        window.IntersectionObserver = class IntersectionObserver {
            constructor(callback) {
                this.callback = callback;
                this.thresholds = [];
            }

            observe(entry) {
                setTimeout(() => {
                    const intersectionRatio = this.getIntersectionRatio(entry.target);
                    const isIntersecting = intersectionRatio > 0;

                    this.callback([{ isIntersecting, intersectionRatio: isIntersecting ? 0.5 : 0 }], {
                        isIntersecting
                    });
                }, 100);
            }

            getIntersectionRatio(element) {
                const rect = element.getBoundingClientRect();
                const windowHeight = window.innerHeight;
                return Math.max(0, Math.min(1, 1 - (rect.bottom / windowHeight)));
            }
        };
    }
}

// Add common classes and utility functions
window.colorlib = {
    initialize: function() {
        console.log('Colorlib templates initialized');
    },

    formatDate: function(dateString) {
        const options = { year: 'numeric', month: 'long', day: 'numeric' };
        return new Date(dateString).toLocaleDateString('en-US', options);
    },

    formatCurrency: function(amount) {
        return '₹' + amount.toLocaleString('en-IN');
    }
};

// Initialize when DOM is loaded
window.addEventListener('DOMContentLoaded', () => {
    window.colorlib.initialize();
});