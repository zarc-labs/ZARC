# SPDX-License-Identifier: Apache-2.0
"""Selected ROS 2 Jazzy native service candidate using generated bounded IDL."""
import os
from time import monotonic
from uuid import uuid4

from .service_ipc import IncarnationClient, IncarnationEndpoint, encode, decode, integer


def ros_dependency():
    if os.environ.get('ROS_DISTRO') != 'jazzy':
        raise RuntimeError('source selected ROS 2 Jazzy environment')
    os.environ['ROS_AUTOMATIC_DISCOVERY_RANGE'] = 'LOCALHOST'
    os.environ.pop('ROS_STATIC_PEERS', None)
    import rclpy
    from rclpy.context import Context
    from rclpy.executors import SingleThreadedExecutor
    from zarc_service_fixture_interfaces.srv import Exchange
    return rclpy, Context, Exchange, SingleThreadedExecutor


def node_for(domain):
    rclpy, Context, Exchange, SingleThreadedExecutor = ros_dependency()
    context = Context()
    rclpy.init(args=[], context=context, domain_id=integer(domain, 0, 100))
    try:
        node = rclpy.create_node('zarc_service_' + uuid4().hex, context=context)
    except BaseException:
        context.shutdown()
        raise
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    return context, node, Exchange, executor


def serve_ros(domain, service, ready, stop):
    context, node, Exchange, executor = node_for(domain)
    endpoint = IncarnationEndpoint()
    def handle(request, response):
        try:
            result = endpoint.run(decode(request.request_json.encode()))
        except (ValueError, UnicodeError, RecursionError):
            result = endpoint.refuse()
        response.response_json = encode(result)[4:].decode()
        return response
    try:
        binding = node.create_service(Exchange, service, handle)
        ready.set()
        deadline = monotonic() + 60
        while not stop.is_set() and monotonic() < deadline:
            executor.spin_once(timeout_sec=.1)
        node.destroy_service(binding)
    finally:
        executor.shutdown(timeout_sec=2)
        node.destroy_node()
        context.shutdown()


class ROSAdapter(IncarnationClient):
    def __init__(self, domain, service):
        super().__init__()
        self.context, self.node, self.Exchange, self.executor = node_for(domain)
        self.failed = False
        self.closed = False
        try:
            self.binding = self.node.create_client(self.Exchange, service)
        except BaseException:
            self.executor.shutdown(timeout_sec=2)
            self.node.destroy_node()
            self.context.shutdown()
            raise

    def close(self):
        if self.closed:
            return
        self.closed = self.failed = True
        self.incarnation = self.epoch = None
        try:
            self.node.destroy_client(self.binding)
        finally:
            try:
                self.executor.shutdown(timeout_sec=2)
            finally:
                self.node.destroy_node()
                self.context.shutdown()

    def _exchange(self, request):
        if self.failed:
            raise RuntimeError('ROS session unavailable')
        if not self.binding.wait_for_service(timeout_sec=5):
            raise TimeoutError('ROS service unavailable')
        message = self.Exchange.Request()
        message.request_json = encode(request)[4:].decode()
        future = self.binding.call_async(message)
        self.executor.spin_until_future_complete(future, timeout_sec=4)
        if not future.done():
            self.binding.remove_pending_request(future)
            self.failed = True
            raise TimeoutError('ROS response unknown; no retry')
        response = future.result()
        if response is None:
            self.failed = True
            raise RuntimeError('ROS response unavailable; no retry')
        value = decode(response.response_json.encode())
        if type(value.get('ok')) is not bool:
            self.failed = True
            raise ValueError('invalid ROS fixture reply status')
        return value
