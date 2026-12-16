/* SPDX-License-Identifier: Apache-2.0 */
/* Host micro-ROS candidate: isolated XRCE Agent, generated bounded service. */
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <rcl/rcl.h>
#include <rclc/rclc.h>
#include <rclc/executor.h>
#include <rmw_microros/rmw_microros.h>
#include <rosidl_runtime_c/string_functions.h>
#include <zarc_service_fixture_interfaces/srv/exchange.h>

#define CHECK(x) do { if ((x) != RCL_RET_OK) { fprintf(stderr, "FAIL line %d\n", __LINE__); goto cleanup; } } while (0)
#define FINALIZE(x) do { if ((x) != RCL_RET_OK) { fprintf(stderr, "FAIL cleanup line %d\n", __LINE__); ok = false; } } while (0)
static bool received;
static void callback(const void *msg) { (void)msg; received = true; }

static bool exchange(rcl_client_t *client, rclc_executor_t *executor,
    zarc_service_fixture_interfaces__srv__Exchange_Request *req,
    zarc_service_fixture_interfaces__srv__Exchange_Response *res,
    const char *input, const char *expected) {
    int64_t sequence = 0;
    if (!rosidl_runtime_c__String__assign(&req->request_json, input)) return false;
    received = false;
    if (rcl_send_request(client, req, &sequence) != RCL_RET_OK) return false;
    for (unsigned i = 0; i < 80 && !received; ++i) {
        rcl_ret_t rc = rclc_executor_spin_some(executor, RCL_MS_TO_NS(50));
        if (rc != RCL_RET_OK && rc != RCL_RET_TIMEOUT) return false;
    }
    return received && (!expected || (res->response_json.size == strlen(expected) &&
        !memcmp(res->response_json.data, expected, strlen(expected))));
}

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    char *end = NULL;
    errno = 0;
    unsigned long port = strtoul(argv[1], &end, 10);
    if (errno || end == argv[1] || *end || port < 1 || port > 65535) return 2;
    errno = 0;
    unsigned long domain = strtoul(argv[2], &end, 10);
    if (errno || end == argv[2] || *end || domain > 100 ||
        strncmp(argv[3], "/zarc_fixture_", 14)) return 2;
    bool ok = false;
    bool options_ready = false, support_ready = false, node_ready = false;
    bool client_ready = false, req_ready = false, res_ready = false, executor_ready = false;
    rcl_allocator_t allocator = rcl_get_default_allocator();
    rcl_init_options_t options = rcl_get_zero_initialized_init_options();
    rclc_support_t support = {0};
    rcl_node_t node = rcl_get_zero_initialized_node();
    rcl_client_t client = rcl_get_zero_initialized_client();
    zarc_service_fixture_interfaces__srv__Exchange_Request req;
    zarc_service_fixture_interfaces__srv__Exchange_Response res;
    rclc_executor_t executor = rclc_executor_get_zero_initialized_executor();
    CHECK(rcl_init_options_init(&options, allocator));
    options_ready = true;
    CHECK(rcl_init_options_set_domain_id(&options, domain));
    if (rmw_uros_options_set_udp_address("127.0.0.1", argv[1],
        rcl_init_options_get_rmw_init_options(&options)) != RMW_RET_OK) goto cleanup;
    CHECK(rclc_support_init_with_options(&support, 0, NULL, &options, &allocator));
    support_ready = true;
    CHECK(rclc_node_init_default(&node, "zarc_micro_peer", "", &support));
    node_ready = true;
    CHECK(rclc_client_init_default(&client, &node,
        ROSIDL_GET_SRV_TYPE_SUPPORT(zarc_service_fixture_interfaces, srv, Exchange), argv[3]));
    client_ready = true;
    if (!zarc_service_fixture_interfaces__srv__Exchange_Request__init(&req)) goto cleanup;
    req_ready = true;
    if (!zarc_service_fixture_interfaces__srv__Exchange_Response__init(&res)) goto cleanup;
    res_ready = true;
    static char reserve[8193];
    memset(reserve, ' ', sizeof(reserve)-1);
    if (!rosidl_runtime_c__String__assignn(&res.response_json, reserve, sizeof(reserve)-1)) goto cleanup;
    res.response_json.size = 0; res.response_json.data[0] = '\0';
    CHECK(rclc_executor_init(&executor, &support.context, 1, &allocator));
    executor_ready = true;
    CHECK(rclc_executor_add_client(&executor, &client, &res, callback));
    /* Handshake with the independent service. Only the exact fixture response
     * is accepted, and the 32 hexadecimal identity bytes are copied. */
    static const char prefix[] = "{\"ok\":true,\"stamp\":{\"domain\":\"fixture-logical-tick\",\"epoch\":1,\"tick\":0,\"sequence\":0},\"qos\":\"bounded-replay-detect-gap\",\"incarnation\":\"";
    char incarnation[33] = {0}, request[384], expected[384];
    ok = exchange(&client, &executor, &req, &res, "{\"wire\":1,\"op\":\"hello\"}", NULL);
    const size_t n = sizeof(prefix)-1;
    if (ok) {
        const char *raw = res.response_json.data;
        ok = raw && res.response_json.size == n+34 && !memcmp(raw,prefix,n)
             && raw[n+32]=='"' && raw[n+33]=='}';
        if (ok) {
            for (size_t i=0;i<32;i++) {
                const char ch=raw[n+i];
                if (!((ch>='0'&&ch<='9')||(ch>='a'&&ch<='f'))) {ok=false;break;}
                incarnation[i]=ch;
            }
        }
    }
    if (ok) {
        int a=snprintf(request,sizeof request,
            "{\"wire\":1,\"op\":\"register\",\"epoch\":1,\"service\":\"micro-speed\",\"major\":1,\"minor\":0,\"incarnation\":\"%s\"}",incarnation);
        int b=snprintf(expected,sizeof expected,
            "{\"ok\":true,\"stamp\":{\"domain\":\"fixture-logical-tick\",\"epoch\":1,\"tick\":0,\"sequence\":0},\"incarnation\":\"%s\"}",incarnation);
        ok=a>0&&(size_t)a<sizeof request&&b>0&&(size_t)b<sizeof expected&&
            exchange(&client,&executor,&req,&res,request,expected);
    }
    if (ok) {
        int a=snprintf(request,sizeof request,
            "{\"wire\":1,\"op\":\"call\",\"epoch\":1,\"service\":\"micro-speed\",\"major\":1,\"minor\":0,\"method\":\"echo\",\"value\":42,\"incarnation\":\"%s\"}",incarnation);
        int b=snprintf(expected,sizeof expected,
            "{\"ok\":true,\"value\":42,\"stamp\":{\"domain\":\"fixture-logical-tick\",\"epoch\":1,\"tick\":0,\"sequence\":0},\"incarnation\":\"%s\"}",incarnation);
        ok=a>0&&(size_t)a<sizeof request&&b>0&&(size_t)b<sizeof expected&&
            exchange(&client,&executor,&req,&res,request,expected);
    }
cleanup:
    if (executor_ready) FINALIZE(rclc_executor_fini(&executor));
    if (res_ready) zarc_service_fixture_interfaces__srv__Exchange_Response__fini(&res);
    if (req_ready) zarc_service_fixture_interfaces__srv__Exchange_Request__fini(&req);
    if (client_ready) FINALIZE(rcl_client_fini(&client, &node));
    if (node_ready) FINALIZE(rcl_node_fini(&node));
    if (support_ready) FINALIZE(rclc_support_fini(&support));
    if (options_ready) FINALIZE(rcl_init_options_fini(&options));
    if (!ok) return 1;
    puts("ZARC_MICRO_SERVICE_PASS");
    return 0;
}
