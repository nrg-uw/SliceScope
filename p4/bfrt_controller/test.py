
import grpc
import bfrt_grpc.bfruntime_pb2
import bfrt_grpc.bfruntime_pb2_grpc
import bfrt_grpc.client as gc

bfrt_ip = "localhost"
bfrt_port = "50052"  # 50052
device_id = 0

interface = gc.ClientInterface(
    f"{bfrt_ip}:{bfrt_port}", client_id=0, device_id=0)
bfrt_info = interface.bfrt_info_get()
# print(bfrt_info)

# print(bfrt_info.parsed_info)

# print(interface.)

# # print bfrt_info to file
# with open("bfrt_info_ipfwd.txt", "w") as f:
#     f.write(str(bfrt_info))

# table = bfrt_info.table_get("ipv4_lpm")
# target = gc.Target(device_id, pipe_id=0xFFFF)


# def list_tables(bfrt_info):
#     for key in sorted(bfrt_info.table_dict.keys()):
#         print(key)


# list_tables(bfrt_info)


# print(v.to_dict(), k.to_dict())
# print(v.to_dict(), k.to_dict(), file=open("smac.txt", "w"))


#  # Add broadcast entry
#         self.table.entry_add(self.target, [
#             self.table.make_key([
#                 self.gc.KeyTuple('hdr.ethernet.dst_addr', 'ff:ff:ff:ff:ff:ff')
#             ])
#         ], [
#             self.table.make_data([self.gc.DataTuple('flood_mgid', self.mgid)],
#                                  'Ingress.forwarder.flood')
#         ])

# self.table.entry_add(self.target, [
#             self.table.make_key(
#                 [self.gc.KeyTuple('hdr.ethernet.dst_addr', mac_address)])
#         ], [
#             self.table.make_data([self.gc.DataTuple('egress_port', dev_port)],
#                                  'Ingress.forwarder.set_egress_port')
#         ])

# def remove_entry(self, mac_address):
#         ''' Remove one entry '''
#         self.table.entry_del(self.target, [
#             self.table.make_key(
#                 [self.gc.KeyTuple('hdr.ethernet.dst_addr', mac_address)])
#         ])
