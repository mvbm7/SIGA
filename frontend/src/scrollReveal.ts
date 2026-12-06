const targets = 'main .page-heading, main .panel'

export function observeScrollReveals(root: HTMLElement) {
  if (typeof IntersectionObserver === 'undefined') return
  const observed = new WeakSet<Element>()
  const viewport = new IntersectionObserver(entries => {
    for (const { target, isIntersecting } of entries) {
      if (!isIntersecting) continue
      target.classList.add('scroll-revealed')
      viewport.unobserve(target)
    }
  }, { rootMargin: '0px 0px -24px 0px' })

  function observe(element: Element) {
    if (!element.matches(targets) || observed.has(element) || element.parentElement?.closest('.panel')) return
    observed.add(element)
    viewport.observe(element)
  }

  root.querySelectorAll(targets).forEach(observe)
  new MutationObserver(changes => {
    for (const { target, addedNodes, removedNodes } of changes) {
      if (target instanceof Element && target.closest('.panel')) continue
      for (const node of Array.from(removedNodes)) {
        if (!(node instanceof Element) || root.contains(node)) continue
        viewport.unobserve(node)
        observed.delete(node)
        node.querySelectorAll('.panel, .page-heading').forEach(element => {
          viewport.unobserve(element)
          observed.delete(element)
        })
      }
      for (const node of Array.from(addedNodes)) {
        if (!(node instanceof Element) || !root.contains(node)) continue
        observe(node)
        node.querySelectorAll(targets).forEach(observe)
      }
    }
  }).observe(root, { childList: true, subtree: true })
}
